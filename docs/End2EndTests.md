# End-to-End Tests

Requirements for the end-to-end tests of HighClaws. For manual test commands,
see [ManualTest.md](ManualTest.md). For how the local environment works, see
[IntegrationTest.md](IntegrationTest.md).

## Framework

- Implement the [e2e](https://github.com/tester-army/e2e) framework in our
  source code, with new test code in `tests/` at the project root.
- Keep the test code modular, preferably aligned with the structure of `app/`:
  - `tests/<component>/*.local.e2e.ts` and `*.online.e2e.ts`: the tests of one
    component.
  - `tests/support/`: code the tests share, such as page helpers, the API
    client and the mock services.
  - `tests/metatest/`: tests of the test program itself.

## Coverage

- **At least the tutorial.** Cover every function in
  `app/ui_console/tutorial/`, and preferably more.
- **End to end first.** Avoid low-granularity tests that may not show whether
  the subject actually works. An integration test may be split into pieces
  where that makes sense.
- **Model responses with real credentials.** A real model answers through our
  pipeline: a connected provider, an included model, and an assistant's reply
  with a follow-up and a tool call.
- **One test case per function.** The model writing the tests chooses a local
  or an online test for each function, whichever works best and is most
  convenient. A function has both only in extreme cases.

## Local And Online Tests

| Type | Runs against | Account |
| --- | --- | --- |
| Local | The environment set up by the existing `scripts/bootstrap.sh` | Its local test user |
| Online | A given deployed domain, e.g. `highclaws.com` | A new account, whose creation can be part of the test, or the user's own account given by uid |

## Running Tests

| Command | What it does |
| --- | --- |
| `./tests/run.sh local` | Tests the environment of `scripts/bootstrap.sh`, set up first if needed |
| `./tests/run.sh local --billing` | Tests plans and payments through Stripe sandbox checkout |
| `./tests/run.sh online --domain D --uid N` | Tests a deployed domain with an existing account; removes what it adds |
| `./tests/run.sh online --domain D --new-account` | Signs up, runs every online test, then deletes the account |
| `./tests/run.sh logins` | Opens the sign-in pages of Google and GitHub in your browser, for you to sign in |
| `./tests/run.sh metatest` | Tests the test program, without any environment |

`./tests/run.sh --help` lists all options. Options after `--` go to `e2e run`,
such as `-- --grep Search`.

- Run tests only by an explicit command.
- Ctrl+C stops a run. The tests that are running clean up first, and a new
  account is still deleted.
- Tests remove only what they added. Most of it is named after the test's ID,
  such as `t-1b9222`.
- A local run uses the sandbox that is there. Meanwhile, its default assistant
  has a mock model, no name of its own, no messaging app and no vault. At the
  end, it gets its own settings back. Not brought back are the open tabs of the
  shared browser and the password of File Sync, which one test renews. An empty
  `uploads` worktree can stay, because attaching a file creates it.
- If a local run is killed, for example because the memory runs out, the default
  assistant keeps the mock model. Give it its model and name again in the
  console.
- `--new-account` signs up as an alias of your Gmail address, such as
  `you+e2e-1b9222@gmail.com`. All aliases share one free trial, so the test
  resets its hours with `hc admin invite generate`, which needs
  `secrets/cli.json`.
- Linking Google and GitHub accounts needs your browser at
  `test_browser.cdp_url`, signed in to `test_browser.google_account` and
  `test_browser.github_account`. Neither may have an account on the tested
  domain. Only the provider's pages open there, in a tab that closes again.
- With `--uid`, the default assistant uses an included model for a few minutes
  and then gets its own model back.
- Tests of the `hc` command use the one in `cli/dist`. They are skipped while it
  is missing or older than its source.
- The tests of `--billing` need the Stripe values that
  [ManualTest.md](ManualTest.md) describes, and a server's `*.token` file in
  `secrets/provision/pve/`, which `scripts/pve_save_secrets.sh` saves. Without
  such a file, no server has room for a sandbox.
- Tests that share a resource, such as the shared browser's active tab, have
  the tag `alone` and run one at a time after the others.
- Tests that delete the sandbox have the tag `last`. They run at the end, and
  only after a confirmation or with `--delete-sandbox`.
- Do not add a CI/CD or GitHub Actions pipeline that triggers tests
  automatically. That is left for the future.

## Mock Data And Credentials

- Mock data as much as possible.
- When a test needs an account or a credential, ask the user for it, and use a
  mock placeholder until it is provided.
- Keep these values in `secrets/tests.yml`, which git ignores. Its template
  `templates/tests.yml` describes each entry. Copy it, then fill in the values
  you have:

  ```sh
  cp templates/tests.yml secrets/tests.yml
  ```

- A test whose values are missing is skipped, and the output names the entries
  it needs. Once they are set, the same command runs the real test.
- Never print the values. Reports show `<secret:entry.name>` instead.

## Output

- Print what the test program is doing in a clear, readable format.
- Show multiple lines of progress when tests run in parallel.

## Out Of Scope

- **PVE functions.** Testing them would require buying spare PVE machines.
  End-to-end tests use the environment simulated by `scripts/bootstrap.sh`.
- **Third-party software**, except the major functions we provide on top of
  it. For example, do not test whether the open-source stealth browser is
  really stealthy.
- **Imitated sign-in pages.** No code may imitate a sign-in page, neither that
  of another company nor a made-up one. Tests that need one are skipped with a
  short reason.
- **Mobile tests**, for now: anything that needs a phone or a simulated
  smartphone environment.
