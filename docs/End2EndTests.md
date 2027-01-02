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
- **Only what a user can reach.** Do not test `hc admin` or other admin
  operations. A test may use one only to set up what it tests.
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
| Online | The deployed domain set as `online.domain` in `secrets/tests.yml` | The account identified by `online.login_code` or a new account |

## Running Tests

| Command | What it does |
| --- | --- |
| `./tests/run.sh local` | Tests the environment of `scripts/bootstrap.sh`, set up first if needed |
| `./tests/run.sh local --billing` | Tests plans and payments through Stripe sandbox checkout |
| `./tests/run.sh online` | Creates a temporary sandbox on the existing account and deletes it with its storage after the run |
| `./tests/run.sh online --no-sandbox` | Uses the existing account and skips sandbox tests |
| `./tests/run.sh online --new-account` | Runs the full suite with a temporary account and sandbox. Requires [admin access](#admin-access-in-online-tests) for setup. |
| `./tests/run.sh online --new-account --no-sandbox` | Signs up, skips sandbox tests, then deletes the account |
| `./tests/run.sh logins` | Opens the test browser for you to sign in to Google and GitHub, once |
| `./tests/run.sh metatest` | Tests the test program, without any environment |

`./tests/run.sh --help` lists all options. Options after `--` go to `e2e run`,
such as `-- --grep Search`.

- Run tests only by an explicit command.
- Ctrl+C stops a run. The runner still cleans up the temporary sandbox or new account.
- Online tests remove only what they added. Most of it is named after the test's ID,
  such as `t-1b9222`.
- A local run uses the sandbox that is there. Meanwhile, its default assistant
  has a mock model, no name of its own, no messaging app and no vault. At the
  end, it gets its own settings back. Not brought back are the open tabs of the
  shared browser and the password of File Sync, which one test renews. An empty
  `uploads` worktree can stay, because attaching a file creates it.
- If a local run is killed, for example because the memory runs out, the default
  assistant keeps the mock model. Give it its model and name again in the
  console.
- `--new-account` signs up with an alias of your Gmail address, such as
  `you+e2e9222@gmail.com`. Gmail ignores everything from the `+` to the `@`, so
  the code arrives in your normal inbox, while the site sees a new address.
- Linking Google and GitHub accounts uses a test browser of its own, kept in
  `tests/.e2e/profile/`. Sign in there once with `./tests/run.sh logins`.
- The AI model of `test_agent` handles the pages of Google and GitHub, which can
  change at any time. Our own pages are clicked by script, so that a button that
  does nothing fails the test.
- **Warning:** the linking tests delete any account on the tested domain that
  this Google or GitHub account opens. They stop instead at one that has ever
  had a plan, unless the tests signed it up.
- For an existing account, the runner reads the UID from the login code. Sandbox tests
  need spare compute units and included model quota. Tests can read existing sandbox statuses.
  All sandbox writes and chats target the sandbox created by this run.
- Tests of the `hc` command use the one in `cli/dist`. They are skipped while it
  is missing or older than its source.
- The tests of `--billing` need the Stripe values that
  [ManualTest.md](ManualTest.md) describes, and a server's `*.token` file in
  `secrets/provision/pve/`, which `scripts/pve_save_secrets.sh` saves. Without
  such a file, no server has room for a sandbox.
- Tests that share a resource, such as the shared browser's active tab, have
  the tag `alone` and run one at a time after the others.
- Local tests can replace or delete the sandbox without confirmation. Tests
  tagged `last` run after the other local tests.
- Do not add a CI/CD or GitHub Actions pipeline that triggers tests
  automatically. That is left for the future.

### Admin Access in Online Tests

Online tests share a deployment with real users. A test must never read or
change another user's data. Keep admin access to the minimum needed for setup.
With admin privileges, a wrong account ID could let cleanup delete a real
user's data. Running the test as an admin could also hide permission errors
that would block an ordinary user.

Use only the test user's credentials and dedicated accounts for external
services such as Gmail, Google and GitHub. The test user never needs admin
privileges.

The runner needs admin access only when creating a sandbox with `--new-account`.
Gmail aliases share one free trial even after earlier test accounts are
deleted. Once those hours run out, a new alias can sign up but cannot create
a sandbox.

The table shows the complete call chain. Only invite code generation requires
admin credentials from `secrets/cli.json` because codes can grant trial hours
and model credits.

| Call site | Call |
| --- | --- |
| `tests/run.sh` | `run_group 'online create-sandbox' --tag create-sandbox` |
| `tests/rq_provision/create-sandbox.online.e2e.ts` | `resetTrial(api)` for a new account only |
| `tests/support/account.ts` | `hc admin invite generate --trial_hours_addition 0` |

The test user redeems the single-use code with ordinary account permissions.
This resets the trial clock for all accounts linked to the same mailbox
without granting extra hours. Use a dedicated test mailbox for this reason.

Keep this list current. For each new admin call, explain why ordinary account
permissions are insufficient.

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
