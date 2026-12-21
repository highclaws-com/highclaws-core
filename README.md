## Setup
```sh
git submodule update --init --recursive
```

Copy and fill in `./secrets` from `./templates`.

### Test Locally

Run the central services and one sandbox on this machine:
```sh
./scripts/bootstrap.sh setup
./scripts/bootstrap.sh --prebuild-local-sandbox
./scripts/bootstrap.sh --provision-local-sandbox
```
Then run the printed `update_local_hosts.sh` command on your browser host,
and log in with the printed test user.
See `./scripts/bootstrap.sh --help` for other actions.

### Host in Production

See [docs/Bootstrap.md](docs/Bootstrap.md).

You are solely responsible for a copy you host, including the provider
accounts you connect to it. See
[Self-hosted copies](NOTICE.md#self-hosted-copies).
