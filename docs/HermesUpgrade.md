# Hermes Upgrade

Our Hermes fork lives in `app/sandbox_env_default/hermes/fork`, with
`hermes-origin` pointing to upstream `NousResearch/hermes-agent`.

Do not finish a bump without the install-stamp update at the end: a stale
`hermes/install-stamp.json` makes `hermes --version` report the old release
and silently blocks catalog plugins gated on a newer Hermes.

1. Start a new branch from the latest upstream release tag, not from
   `main`/`master`. Name it after the previous branch with today's date,
   e.g. `highclaws-br-2026-1024` -> `highclaws-br-2026-1211`:

   ```sh
   cd app/sandbox_env_default/hermes/fork
   git fetch hermes-origin --tags
   tag=$(gh release view --repo NousResearch/hermes-agent \
     --json tagName -q .tagName)
   git switch -c highclaws-br-2026-1211 "$tag"
   ```

2. List our commits on the previous branch:

   ```sh
   prev=highclaws-br-2026-1024
   git log --no-merges --reverse --format='%h %s' \
     $(git merge-base $prev hermes-origin/main)..$prev
   ```

3. Evaluate each commit carefully. Drop the ones upstream already covers,
   and drop pairs of our own commits that cancel out, e.g. one that disables
   a feature and a later one that re-enables it. Apply the rest without
   committing, resolving conflicts on top of the upstream code:

   ```sh
   git cherry-pick -n <commit>
   ```

4. Check our customizations outside the fork, `hermes/plugins/` and
   `hermes/hooks/`, against the new upstream code: they call private gateway
   methods and hook names that upstream may rename.

5. Run the Hermes tests of every area our commits touch, e.g.:

   ```sh
   scripts/run_tests.sh tests/cron/ tests/hermes_cli/test_backup*.py
   ```

   A failing test is ours only if it passes on the pristine release. Run it
   from a throwaway worktree of the tag to compare:

   ```sh
   git worktree add --detach /tmp/hermes-base "$tag"
   scripts/run_tests.sh /tmp/hermes-base/tests/cron/test_foo.py
   git worktree remove --force /tmp/hermes-base
   ```

   Plugin tests skip silently unless they can find the fork:

   ```sh
   HERMES_AGENT_ROOT="$PWD" scripts/run-in-hermes-env \
     python -m pytest ../plugins/naonao/tests
   ```

6. From the repo root, build and provision a local sandbox with the fork,
   which covers both upstream Hermes and our customizations:

   ```sh
   ./scripts/bootstrap.sh setup
   ./scripts/bootstrap.sh --reset-local-sandbox
   ./scripts/bootstrap.sh --prebuild-local-sandbox
   ./scripts/bootstrap.sh --provision-local-sandbox
   ```

   Then, in the sandbox, check that `hermes-gateway` is running without new
   errors in `docker logs`, that an agent backup through
   `PUT http://sandbox_mgr:8000/api/v1/agents/backup` writes a valid zip, and
   that a one-shot `--no-agent` cron job sends its `job:end` event to
   `sandbox_event`. Fix any issue and repeat until it passes cleanly.

7. Stage the changes for review. Do not commit or push before the review.
   The reviewer sets the pace: after staging, present the change and wait.
   Do not ask for approval or offer to commit, and do not bring up pending
   commits in other modules, e.g. a staged `app/sandbox_mgr` change, until
   the reviewer asks.

8. After the fork commit, update `hermes/install-stamp.json` in
   `app/sandbox_env_default` and commit it in that submodule as part of the
   bump. It must name the fork commit; a stamp left at an older release makes
   `hermes --version` report that release and blocks catalog plugins gated on
   a newer Hermes (a `0.21.7` stamp blocked `google`, which needs `>=0.23.6`,
   after the 1.0.2 bump). Keep its other fields; the stamp generator in the
   fork adds fields that change runtime behavior.

   ```sh
   git rev-parse HEAD                    # "commit"
   echo "${tag#v}"                       # "baseVersion"
   git rev-list --count "$tag"..HEAD     # "distance"
   ```

   `displayVersion` is `<baseVersion>+<distance>.sandbox`, e.g.
   `1.0.2+9.sandbox`. The stamp's `commit` must equal `git rev-parse HEAD`
   in the fork.
