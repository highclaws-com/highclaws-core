#!/usr/bin/env bash
set -eo pipefail

usage() {
    cat <<EOF
Usage: $0 --changed-since [BEFORE]
       $0 [--images [--sandbox]] [--cdn] [--notice-worker] [MODULE ...]

  --changed-since [BEFORE]  Compare app/ modules between BEFORE and HEAD
                            (default origin/deploy; an unavailable commit prints all)
  --images                  Build and push the image of each MODULE
  --sandbox                 Use sandbox_server.yml instead of swarm_service.yml
  --cdn                     Build and publish the CDN assets of each MODULE
  --notice-worker           Deploy the notice worker if MODULE is ui_notice
                            (delete it if its MODE is off)
  -h, --help                Show this help

Each target silently skips a MODULE it cannot publish.
EOF
}

changed_modules() {
    before=${1:-origin/deploy}
    if git rev-parse -q --verify "$before^{commit}" >/dev/null; then
        git diff --name-only "$before" HEAD -- app/
    # Histories may have diverged. Download the missing commit and compare directly.
    elif [[ $before != all ]] && git fetch --depth=1 --no-recurse-submodules origin "$before"; then
        git diff --name-only FETCH_HEAD HEAD -- app/
    else
        git ls-tree --name-only HEAD app/
    fi | cut -d/ -f2 | sort -u
}

publish_image() {
    module=$1
    service=$(jq -r --arg context "$PWD/app/$module" '
        [.services | to_entries[] | select(.value.build.context == $context) | .key] | first // empty
    ' <<<"$compose_json")
    # An empty module is a submodule that is not checked out: nothing to build.
    if [ -z "$service" ] || [ -z "$(ls -A "app/$module")" ]; then
        return
    fi
    docker compose -f "$compose" build "$service"
    docker compose -f "$compose" push "$service"
}

publish_cdn() (
    module=$1
    if [ "$module" = ui_notice ]; then
        export VITE_UI_LAYOUT_DEBUG=$UI_LAYOUT_DEBUG
        export VITE_SUPPORT_EMAIL=help@$GATEWAY_DOMAIN
    else
        args=$(jq -r --arg service "$module" '
            .services[$service].build.args // {} | to_entries[] | "\(.key)=\(.value)"
        ' <<<"$compose_json")
        if [ -z "$args" ]; then
            exit 0
        fi
        while IFS= read -r arg; do
            export "$arg"
        done <<<"$args"
    fi
    app=app/$module
    repository=cdn-${module//_/-}
    commit=$(git rev-parse HEAD)
    cdn_ref=sha-${commit:0:12}
    ref=${GITHUB_REF:-$(git symbolic-ref -q HEAD || git describe --tags --exact-match)}
    remote=$(git remote get-url origin)
    remote=${remote%.git}
    remote=${remote%/*}/$repository.git
    if [ -n "${CDN_REPO_TOKEN:-}" ]; then
        remote=${remote/https:\/\//https:\/\/x-access-token:$CDN_REPO_TOKEN@}
    fi
    clone=$(mktemp -d)
    trap 'rm -rf "$clone"' EXIT
    export VITE_CDN_PREFIX=$CDN_URL/$repository/$cdn_ref
    npm ci --no-audit --no-fund --prefix "$app"
    npm run build --prefix "$app"
    mkdir -p "$app/dist/assets"
    cp assets/* "$app/dist/assets/"
    git clone --single-branch --branch deploy "$remote" "$clone"
    if [ ! -d "$clone/$cdn_ref" ]; then
        cp -a "$app/dist" "$clone/$cdn_ref"
    fi
    cd "$clone"
    if [ "${GITHUB_ACTIONS:-}" = true ]; then
        git config user.name github-actions
        git config user.email github-actions@github.com
    fi
    # Deploy pushes keep this build plus the 99 most recently published others.
    if [ "$ref" = refs/heads/deploy ]; then
        for dir in sha-*; do
            [ "$dir" = "$cdn_ref" ] && continue
            echo "$(git log -1 --format=%ct -- "$dir") $dir"
        done | sort -rn | tail -n +100 | cut -d' ' -f2 | xargs -r rm -rf
    fi
    git add --all
    if ! git diff --cached --quiet; then
        git commit --message "Publish $commit"
        git push origin HEAD:deploy
    fi
)

deploy_notice_worker() {
    module=$1
    if [ "$module" != ui_notice ]; then
        return
    fi
    export CLOUDFLARE_API_TOKEN=${CF_DNS_API_TOKEN:?}
    export CLOUDFLARE_ACCOUNT_ID=${CF_ACCOUNT_ID:?}
    config=app/ui_notice/wrangler.jsonc
    mode=$(node -p "require('./app/ui_notice/notice.config.js').MODE")
    if [ "$mode" = off ]; then
        npx --yes wrangler@4 deploy --config "$config"
        npx --yes wrangler@4 delete --config "$config" --force
    else
        commit=$(git rev-parse HEAD)
        cdn_prefix=$CDN_URL/cdn-ui-notice/sha-${commit:0:12}
        # Wait for --cdn to publish this commit's notice page, so the Worker
        # never serves a 404 for a missing CDN folder.
        echo "Waiting for $cdn_prefix/index.html"
        until curl -fsS -o /dev/null "$cdn_prefix/index.html"; do
            sleep 15
        done
        npx --yes wrangler@4 deploy \
            --config "$config" \
            --route "${GATEWAY_DOMAIN:?}/*" \
            --var "NOTICE_CDN_PREFIX:$cdn_prefix"
    fi
}

changed_since=
images=
compose=swarm_service.yml
cdn=
notice_worker=
while [ "$#" -gt 0 ]; do
    case "$1" in
        -h | --help) usage; exit 0 ;;
        --changed-since) changed_since=1 ;;
        --images) images=1 ;;
        --sandbox) compose=sandbox_server.yml ;;
        --cdn) cdn=1 ;;
        --notice-worker) notice_worker=1 ;;
        -*) usage >&2; exit 1 ;;
        *) break ;;
    esac
    shift
done

if [ -n "$changed_since" ]; then
    changed_modules "$1"
    exit 0
fi

if [ -z "$images$cdn$notice_worker" ]; then
    usage >&2
    exit 1
fi

if [ -z "${GITHUB_ACTIONS:-}" ]; then
    git switch deploy
    trap 'git checkout -' EXIT
else
    # .github/actions/config-env writes the CONFIG_ENV secret here.
    trap 'rm -f secrets/config.env' EXIT
fi

source ./config.env
compose_json=$(docker compose -f "$compose" config --format json)
git submodule update --init --depth 1 app/ui_console/tutorial

if [ -n "$images" ]; then
    for module in "$@"; do
        publish_image "$module"
    done
fi

if [ -n "$cdn" ]; then
    for module in "$@"; do
        publish_cdn "$module"
    done
fi

if [ -n "$notice_worker" ]; then
    for module in "$@"; do
        deploy_notice_worker "$module"
    done
fi
