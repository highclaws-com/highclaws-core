## Setup
```sh
git submodule update --init --recursive
```

Copy and fill in `./secrets` from `./templates`.

```sh
./scripts/bootstrap.sh --setup
./scripts/bootstrap.sh --provision-swarm-new-node $(hc admin swarm worker-join-info)
# copy the public IP from output below, to the swarm list in ./secrets/cli.json
./scripts/bootstrap.sh --list-swarm-nodes
hc admin swarm post-updates
```

On Cloudflare Domain -> Get your API token:
- add Zone.DNS Edit permission
- add Account.Workers-Scripts Edit permission
- add Zone.Workers-Routes Edit permission
- select Account and Zone Resources to the right account and domain
- set `CF_*` variables in `./secrets/config.env`
- Go to domain Security -> Settings -> Disable Block AI bots (Blocks AI Bots scope: Do not block (off))

On Github core repository, go to `Repo settings` -> `Secrets and variables` -> `Actions`.
In `Repository secrets`, add
- `CDN_REPO_TOKEN` (a fine-grained PAT token, see `./docs/CDN.md`)
- `CONFIG_ENV` (essentially `./secrets/config.env`)
