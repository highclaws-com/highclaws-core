#!/usr/bin/env bash
set -euo pipefail

tests_dir=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
cd "$tests_dir/.."

trap 'exit 130' INT

export E2E_TELEMETRY_DISABLED=1
export PLAYWRIGHT_BROWSERS_PATH="$tests_dir/.browsers"

usage() {
    printf 'Usage: %s COMMAND [OPTIONS] [-- E2E_OPTIONS]\n\n' "$0"
    printf 'Commands:\n'
    printf '  local [--rebuild] [--delete-sandbox] [--billing]\n'
    printf '    Test the environment of scripts/bootstrap.sh, set up first if needed.\n'
    printf '    --rebuild: build all images from the current source first\n'
    printf '    --delete-sandbox: do not ask before deleting an existing sandbox\n'
    printf '    --billing: only the tests that pay through Stripe sandbox checkout;\n'
    printf '      they delete the sandbox and need the Stripe values of bootstrap.sh\n'
    printf '  online --domain DOMAIN (--uid UID | --new-account [--create-sandbox])\n'
    printf '    Test a deployed domain with an existing or a new account.\n'
    printf '    --create-sandbox: let the new account create a sandbox there\n'
    printf '  credentials\n'
    printf '    Copy templates/tests.yml to secrets/tests.yml if it is missing, and list\n'
    printf '    which entries are set.\n'
    printf '  selftest\n'
    printf '    Test this test program, without any environment.\n\n'
    printf 'E2E_OPTIONS are passed to e2e run, e.g. -- --grep Search --workers 1\n'
    printf 'Creating and deleting a new account takes none of them and always runs.\n'
}

fail() {
    printf '%s\n' "$1" >&2
    exit 2
}

confirm() {
    local answer
    if [ ! -t 0 ]; then
        return 1
    fi
    read -r -p "$1 [y/N] " answer
    [ "$answer" = y ]
}

install_packages() {
    if [ ! -d "$tests_dir/node_modules" ]; then
        npm ci --ignore-scripts --no-audit --no-fund --prefix "$tests_dir"
    fi
    "$tests_dir/node_modules/.bin/e2e-web" install chromium > >(grep -v '^BEWARE: ') 2>&1
}

central_container() {
    docker ps -q --filter "label=com.docker.swarm.service.name=swarm-1_$1" | head -n 1
}

ready_sandbox() {
    docker ps --filter label=com.docker.compose.service=sandbox_mgr --filter health=healthy \
        --format '{{.Label "com.docker.compose.project"}}' | head -n 1
}

exit_code=0

run_group() {
    local name=$1
    shift
    printf '\n%s\n' "$name"
    "$tests_dir/node_modules/.bin/e2e" run --config "$tests_dir/e2e.config.ts" \
        --output ".e2e/${name// /-}" --pass-with-no-tests "$@" || exit_code=$?
}

local_environment() {
    local api worker
    api=$(central_container rq_api)
    worker=$(central_container rq_worker)
    export TEST_MODE=local TEST_SANDBOX=$1
    TEST_DOMAIN=$(docker exec "$api" printenv GATEWAY_DOMAIN)
    TEST_ADDRESS=$(docker exec "$worker" printenv LOCALHOST_PUBLIC_IP)
    TEST_TOKEN=$(docker exec "$api" python -c \
        'from task_utils import generate_jwt; print(generate_jwt(2, minutes=720))')
    export TEST_DOMAIN TEST_ADDRESS TEST_TOKEN
}

local_tests() {
    local rebuild=false delete_sandbox=false billing=false
    while [ $# -gt 0 ]; do
        case "$1" in
            --rebuild) rebuild=true ;;
            --delete-sandbox) delete_sandbox=true ;;
            --billing) billing=true ;;
            --) shift; break ;;
            *) fail "Unknown option of local: $1" ;;
        esac
        shift
    done

    local sandbox setup=()
    sandbox=$(ready_sandbox)
    if "$rebuild"; then setup+=(--force-update); fi
    if "$billing"; then
        if [ -n "$sandbox" ]; then
            "$delete_sandbox" || confirm "Delete the sandbox $sandbox?" || fail "Kept $sandbox."
        fi
        install_packages
        trap 'exit_code=$?; ./scripts/bootstrap.sh setup; exit "$exit_code"' EXIT
        ./scripts/bootstrap.sh setup --billing-test "${setup[@]}"
        local_environment ''
        printf 'Billing tests of https://%s\n' "$TEST_DOMAIN"
        run_group billing --tag billing --workers 1 "$@"
        return
    fi

    install_packages
    if [ -z "$(central_container gateway)" ] || "$rebuild"; then
        ./scripts/bootstrap.sh setup "${setup[@]}"
    fi
    if "$rebuild"; then
        if [ -n "$sandbox" ]; then
            "$delete_sandbox" || confirm "Replace the sandbox $sandbox?" || fail "Kept $sandbox."
            ./scripts/bootstrap.sh --reset-local-sandbox
        fi
        ./scripts/bootstrap.sh --prebuild-local-sandbox
        sandbox=
    fi
    if [ -z "$sandbox" ]; then
        if [ -z "$(docker images -q --filter label=com.docker.compose.service=sandbox_mgr)" ]; then
            ./scripts/bootstrap.sh --prebuild-local-sandbox
        fi
        ./scripts/bootstrap.sh --provision-local-sandbox
        sandbox=$(ready_sandbox)
        delete_sandbox=true
    fi

    local_environment "$sandbox"
    ./scripts/bootstrap.sh --set-local-trial-remaining
    printf 'Local tests of https://%s with sandbox %s\n' "$TEST_DOMAIN" "$sandbox"
    docker ps --filter "label=com.docker.compose.project=$sandbox" \
        --filter label=com.docker.compose.service=sandbox_mgr -q |
        xargs docker inspect --format '{{.Image}}' |
        xargs docker image inspect --format 'Sandbox images built {{.Created}}'

    run_group shared --exclude-tag alone,last,billing "$@"
    run_group alone --tag alone --workers 1 "$@"
    if "$delete_sandbox" || confirm "Run the last tests? They delete the sandbox $sandbox."; then
        run_group last --tag last --workers 1 "$@"
    else
        printf '\nlast\nSkipped: these tests delete the sandbox %s. Allow it with --delete-sandbox.\n' \
            "$sandbox"
    fi
}

delete_account() {
    exit_code=$?
    trap 'rm -f "$TEST_ACCOUNT_FILE"; exit 130' INT
    run_group 'online last' --tag last --workers 1
    rm -f "$TEST_ACCOUNT_FILE"
    exit "$exit_code"
}

online_tests() {
    local domain='' uid='' new_account='' create_sandbox=''
    while [ $# -gt 0 ]; do
        case "$1" in
            --domain) domain=${2:?--domain needs a domain}; shift ;;
            --uid) uid=${2:?--uid needs a uid}; shift ;;
            --new-account) new_account=1 ;;
            --create-sandbox) create_sandbox=1 ;;
            --) shift; break ;;
            *) fail "Unknown option of online: $1" ;;
        esac
        shift
    done
    [ -n "$domain" ] || fail 'online needs --domain'
    [ -n "$uid" ] || [ -n "$new_account" ] || fail 'online needs --uid or --new-account'
    [ -z "$uid" ] || [ -z "$new_account" ] || fail 'Use either --uid or --new-account'
    [ -z "$create_sandbox" ] || [ -n "$new_account" ] ||
        fail '--create-sandbox only works with --new-account'

    install_packages

    export TEST_MODE=online TEST_DOMAIN=$domain TEST_UID=$uid TEST_NEW_ACCOUNT=$new_account
    printf 'Online tests of https://%s with %s\n' "$domain" "${uid:+uid $uid}${new_account:+a new account}"
    if [ -n "$new_account" ]; then
        TEST_ACCOUNT_FILE=$(mktemp)
        export TEST_ACCOUNT_FILE
        trap delete_account EXIT
        run_group 'online sign-up' --tag sign-up
        if [ -n "$create_sandbox" ]; then
            run_group 'online create-sandbox' --tag create-sandbox
        fi
    fi
    run_group 'online shared' --exclude-tag sign-up,create-sandbox,alone,last "$@"
    run_group 'online alone' --tag alone --workers 1 "$@"
}

list_credentials() {
    if [ ! -d "$tests_dir/node_modules" ]; then install_packages; fi
    if [ ! -e secrets/tests.yml ]; then
        install -D -m 600 templates/tests.yml secrets/tests.yml
        printf 'Copied templates/tests.yml to secrets/tests.yml.\n'
    fi
    node "$tests_dir/support/credentials.ts"
}

selftest() {
    install_packages
    node --test "$@" "$tests_dir/selftest/*.test.ts"
}

command=${1:---help}
if [ $# -gt 0 ]; then shift; fi
case "$command" in
    local) local_tests "$@" ;;
    online) online_tests "$@" ;;
    credentials) list_credentials ;;
    selftest) selftest "$@" ;;
    --help|-h) usage ;;
    *) usage >&2; exit 2 ;;
esac
exit "$exit_code"
