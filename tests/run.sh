#!/usr/bin/env bash
set -euo pipefail

tests_dir=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
cd "$tests_dir/.."

trap 'exit 130' INT

export E2E_TELEMETRY_DISABLED=1

usage() {
    printf 'Usage: %s COMMAND [OPTIONS] [-- E2E_OPTIONS]\n\n' "$0"
    printf 'Commands:\n'
    printf '  local [--rebuild] [--billing]\n'
    printf '    Test the environment of scripts/bootstrap.sh, set up first if needed.\n'
    printf '    --rebuild: build all images from the current source first\n'
    printf '    --billing: only the tests that pay through Stripe sandbox checkout;\n'
    printf '      they delete the sandbox and need the Stripe values of bootstrap.sh\n'
    printf '  online [--new-account] [--no-sandbox]\n'
    printf '    Use online.login_code from secrets/tests.yml and create a temporary sandbox.\n'
    printf '    --new-account: sign up for a temporary account and delete it after the run\n'
    printf '    --no-sandbox: skip sandbox creation and all tests that need a sandbox\n'
    printf '  logins\n'
    printf '    Sign in to Google and GitHub in the test browser, which stays signed in.\n'
    printf '  metatest\n'
    printf '    Test this test program, without any environment.\n\n'
    printf 'E2E_OPTIONS are passed to e2e run, e.g. -- --grep Search --workers 1\n'
    printf 'Setup and cleanup run independently of E2E_OPTIONS.\n'
    printf 'TEST_HEADED=1 in front of any command shows the browser window.\n'
}

fail() {
    printf '%s\n' "$1" >&2
    exit 2
}

install_packages() {
    if [ ! -d "$tests_dir/node_modules" ]; then
        npm ci --ignore-scripts --no-audit --no-fund --prefix "$tests_dir"
    fi
    "$tests_dir/node_modules/.bin/playwright-core" install --no-shell chromium > >(grep -v '^BEWARE: ') 2>&1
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
    local rebuild=false billing=false
    while [ $# -gt 0 ]; do
        case "$1" in
            --rebuild) rebuild=true ;;
            --billing) billing=true ;;
            --) shift; break ;;
            *) fail "Unknown option of local: $1" ;;
        esac
        shift
    done

    install_packages
    local setup=()
    if "$rebuild"; then setup+=(--force-update); fi
    if "$billing"; then
        trap 'exit_code=$?; ./scripts/bootstrap.sh setup; exit "$exit_code"' EXIT
        ./scripts/bootstrap.sh setup --billing-test "${setup[@]}"
        local_environment ''
        printf 'Billing tests of https://%s\n' "$TEST_DOMAIN"
        run_group billing --tag billing --workers 1 "$@"
        return
    fi

    local sandbox
    sandbox=$(ready_sandbox)
    if [ -z "$(central_container gateway)" ] || "$rebuild"; then
        ./scripts/bootstrap.sh setup "${setup[@]}"
    fi
    if "$rebuild"; then
        if [ -n "$sandbox" ]; then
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
    run_group last --tag last --workers 1 "$@"
}

cleanup_online() {
    exit_code=$?
    trap 'rm -f "$TEST_ACCOUNT_FILE" "$TEST_SANDBOX_FILE"; exit 130' INT
    run_group 'online last' --tag last --workers 1
    rm -f "$TEST_ACCOUNT_FILE" "$TEST_SANDBOX_FILE"
    exit "$exit_code"
}

online_tests() {
    local new_account=false sandbox=true
    while [ $# -gt 0 ]; do
        case "$1" in
            --new-account) new_account=true ;;
            --no-sandbox) sandbox=false ;;
            --) shift; break ;;
            *) fail "Unknown option of online: $1" ;;
        esac
        shift
    done

    install_packages

    export TEST_MODE=online TEST_ACCOUNT_FILE='' TEST_SANDBOX_FILE=''
    if "$new_account" || "$sandbox"; then trap cleanup_online EXIT; fi
    if "$new_account"; then
        printf 'Online tests with a new account\n'
        TEST_ACCOUNT_FILE=$(mktemp)
        run_group 'online sign-up' --tag sign-up
    else
        printf 'Online tests with online.login_code\n'
    fi
    if "$sandbox"; then
        TEST_SANDBOX_FILE=$(mktemp)
        run_group 'online create-sandbox' --tag create-sandbox
        if [ "$exit_code" -ne 0 ]; then exit "$exit_code"; fi
    fi
    run_group 'online shared' --exclude-tag sign-up,create-sandbox,alone,providers,last "$@"
    run_group 'online alone' --tag alone --workers 1 "$@"
    if "$new_account"; then
        TEST_SIGNED_IN=1 run_group 'online providers' --tag providers --workers 1 "$@"
    fi
}

metatest() {
    install_packages
    node --test "$@" "$tests_dir/metatest/*.test.ts"
}

command=${1:---help}
if [ $# -gt 0 ]; then shift; fi
case "$command" in
    local) local_tests "$@" ;;
    online) online_tests "$@" ;;
    logins) install_packages; node "$tests_dir/support/logins.ts" ;;
    metatest) metatest "$@" ;;
    --help|-h) usage ;;
    *) usage >&2; exit 2 ;;
esac
exit "$exit_code"
