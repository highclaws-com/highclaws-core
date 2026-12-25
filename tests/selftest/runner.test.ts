import assert from "node:assert/strict"
import { spawnSync } from "node:child_process"
import { cpSync, existsSync, mkdirSync, readdirSync, readFileSync, statSync, writeFileSync } from "node:fs"
import { join } from "node:path"
import { describe, test } from "node:test"
import { temporaryDir, TESTS } from "./files.ts"

const STUBS = {
  "scripts/bootstrap.sh": `
    echo "bootstrap.sh $*" >> "$STATE/calls"
    case "$1" in
      setup) touch "$STATE/services" ;;
      --prebuild-local-sandbox) touch "$STATE/images" ;;
      --provision-local-sandbox) echo new-sandbox > "$STATE/sandbox" ;;
      --reset-local-sandbox) rm "$STATE/sandbox" ;;
    esac`,
  "bin/docker": `
    case "$*" in
      *com.docker.swarm.service.name*) [ ! -e "$STATE/services" ] || echo container ;;
      *health=healthy*) [ ! -e "$STATE/sandbox" ] || cat "$STATE/sandbox" ;;
      "images -q"*) [ ! -e "$STATE/images" ] || echo image ;;
      *GATEWAY_DOMAIN) echo local.example ;;
      *LOCALHOST_PUBLIC_IP) echo 192.0.2.1 ;;
      *generate_jwt*) echo local-token ;;
      *) echo container ;;
    esac`,
  "templates/tests.yml": "",
  "tests/support/credentials.ts": "",
  "tests/node_modules/.bin/e2e-web": "",
  "tests/node_modules/.bin/e2e": `
    group=$5; shift 6
    echo "$group: $* | $TEST_MODE $TEST_DOMAIN \${TEST_SANDBOX:-no sandbox}" >> "$STATE/calls"
    [ -z "$TEST_ACCOUNT_FILE" ] || stat -c 'account file: mode %a' "$TEST_ACCOUNT_FILE" >> "$STATE/calls"
    if [ "$group" = "$INTERRUPTED" ]; then kill -INT $PPID; exit 130; fi
    [ "$group" != "$FAILING" ]`
}

function machine(exists: string[] = [], env: Record<string, string> = {}) {
  const repo = temporaryDir()
  const state = join(repo, "state")
  mkdirSync(state)
  for (const [name, script] of Object.entries(STUBS)) {
    mkdirSync(join(repo, name, ".."), { recursive: true })
    writeFileSync(join(repo, name), `#!/bin/sh\n${script}\n`, { mode: 0o755 })
  }
  cpSync(join(TESTS, "run.sh"), join(repo, "tests/run.sh"))
  for (const name of exists) writeFileSync(join(state, name), "old-sandbox\n")

  return (...args: string[]) => {
    const { status, stdout, stderr } = spawnSync(join(repo, "tests/run.sh"), args, {
      encoding: "utf8",
      env: { ...process.env, PATH: `${join(repo, "bin")}:${process.env.PATH}`, STATE: state, TMPDIR: state, ...env },
      stdio: ["ignore", "pipe", "pipe"]
    })
    const calls = existsSync(join(state, "calls")) ? readFileSync(join(state, "calls"), "utf8").trim().split("\n") : []
    const left = readdirSync(state).filter((name) => name.startsWith("tmp."))
    return { status, stdout, stderr, calls, left, repo }
  }
}

function groups(calls: string[]): string[] {
  return calls.filter((call) => call.startsWith(".e2e/")).map((call) => call.split(":")[0]!)
}

const RUNNING = ["services", "images", "sandbox"]

describe("arguments", () => {
  for (const [args, message] of [
    [["deploy"], /^Usage: /],
    [["local", "--fast"], /Unknown option of local: --fast/],
    [["online"], /online needs --domain/],
    [["online", "--domain", "example.com"], /online needs --uid or --new-account/],
    [["online", "--domain", "example.com", "--uid", "5", "--new-account"], /Use either --uid or --new-account/],
    [["online", "--domain", "example.com", "--uid", "5", "--create-sandbox"], /only works with --new-account/]
  ] as [string[], RegExp][]) {
    test(`refuses "${args.join(" ")}"`, () => {
      const { status, stderr, calls } = machine(RUNNING)(...args)
      assert.equal(status, 2)
      assert.match(stderr, message)
      assert.deepEqual(calls, [])
    })
  }

  test("prints the usage without arguments", () => {
    const { status, stdout } = machine()()
    assert.equal(status, 0)
    assert.match(stdout, /^Usage: /)
  })
})

describe("credentials", () => {
  test("copies the template once, readable only by its owner", () => {
    const run = machine()
    const { status, repo } = run("credentials")
    const values = join(repo, "secrets/tests.yml")
    assert.equal(status, 0)
    assert.equal(statSync(values).mode & 0o777, 0o600)
    writeFileSync(values, "filled in")
    run("credentials")
    assert.equal(readFileSync(values, "utf8"), "filled in")
  })
})

describe("local", () => {
  test("uses a running environment as it is and keeps its sandbox", () => {
    const { status, stdout, calls } = machine(RUNNING)("local", "--", "--grep", "Search")
    assert.equal(status, 0)
    assert.deepEqual(calls, [
      "bootstrap.sh --set-local-trial-remaining",
      ".e2e/shared: --exclude-tag alone,last,billing --grep Search | local local.example old-sandbox",
      ".e2e/alone: --tag alone --workers 1 --grep Search | local local.example old-sandbox"
    ])
    assert.match(stdout, /these tests delete the sandbox old-sandbox/)
  })

  test("runs the last tests when it may delete the sandbox", () => {
    const { calls } = machine(RUNNING)("local", "--delete-sandbox")
    assert.equal(calls.at(-1), ".e2e/last: --tag last --workers 1 | local local.example old-sandbox")
  })

  test("sets up what is missing, and then may delete its own sandbox", () => {
    const { calls } = machine()("local")
    assert.deepEqual(calls.map((call) => call.split(" --")[0]), [
      "bootstrap.sh setup", "bootstrap.sh", "bootstrap.sh", "bootstrap.sh", ".e2e/shared:", ".e2e/alone:", ".e2e/last:"
    ])
    assert.deepEqual(calls.slice(1, 3), [
      "bootstrap.sh --prebuild-local-sandbox", "bootstrap.sh --provision-local-sandbox"
    ])
  })

  test("asks before it replaces a sandbox", () => {
    const { status, stderr, calls } = machine(RUNNING)("local", "--rebuild")
    assert.equal(status, 2)
    assert.match(stderr, /Kept old-sandbox/)
    assert.deepEqual(calls.filter((call) => /reset|provision|e2e/.test(call)), [])
  })

  test("rebuilds everything when it may", () => {
    const { calls } = machine(RUNNING)("local", "--rebuild", "--delete-sandbox")
    assert.deepEqual(calls.slice(0, 6), [
      "bootstrap.sh setup --force-update",
      "bootstrap.sh --reset-local-sandbox",
      "bootstrap.sh --prebuild-local-sandbox",
      "bootstrap.sh --provision-local-sandbox",
      "bootstrap.sh --set-local-trial-remaining",
      ".e2e/shared: --exclude-tag alone,last,billing | local local.example new-sandbox"
    ])
  })

  test("tests billing without a sandbox and gives the mock plan back", () => {
    const { calls } = machine(["services"])("local", "--billing")
    assert.deepEqual(calls, [
      "bootstrap.sh setup --billing-test",
      ".e2e/billing: --tag billing --workers 1 | local local.example no sandbox",
      "bootstrap.sh setup"
    ])
  })

  test("asks before billing tests cost the sandbox", () => {
    const { status, calls } = machine(RUNNING)("local", "--billing")
    assert.equal(status, 2)
    assert.deepEqual(calls, [])
  })

  test("runs every group and fails when one of them fails", () => {
    const { status, calls } = machine(RUNNING, { FAILING: ".e2e/shared" })("local")
    assert.equal(status, 1)
    assert.deepEqual(groups(calls), [".e2e/shared", ".e2e/alone"])
  })

  test("starts nothing more after Ctrl+C", () => {
    const { status, calls } = machine(RUNNING, { INTERRUPTED: ".e2e/shared" })("local", "--delete-sandbox")
    assert.equal(status, 130)
    assert.deepEqual(groups(calls), [".e2e/shared"])
  })

  test("gives the mock plan back after Ctrl+C", () => {
    const { status, calls } = machine(["services"], { INTERRUPTED: ".e2e/billing" })("local", "--billing")
    assert.equal(status, 130)
    assert.equal(calls.at(-1), "bootstrap.sh setup")
  })
})

describe("online", () => {
  test("never runs tests that change the account of --uid", () => {
    const { status, calls } = machine()("online", "--domain", "example.com", "--uid", "5")
    assert.equal(status, 0)
    assert.deepEqual(calls, [
      ".e2e/online-shared: --exclude-tag sign-up,create-sandbox,alone,last | online example.com no sandbox",
      ".e2e/online-alone: --tag alone --workers 1 | online example.com no sandbox"
    ])
  })

  test("creates an account first, deletes it last, and leaves no file of it", () => {
    const { calls, left } = machine()("online", "--domain", "example.com", "--new-account", "--create-sandbox")
    assert.deepEqual(groups(calls), [
      ".e2e/online-sign-up", ".e2e/online-create-sandbox", ".e2e/online-shared", ".e2e/online-alone", ".e2e/online-last"
    ])
    assert.equal(calls.filter((call) => call === "account file: mode 600").length, 5)
    assert.deepEqual(left, [])
  })

  test("creates and deletes the account whatever tests are chosen", () => {
    const { calls } = machine()("online", "--domain", "example.com", "--new-account", "--", "--grep", "Safe Connect")
    assert.deepEqual(calls.filter((call) => call.startsWith(".e2e/")).map((call) => call.split(" | ")[0]), [
      ".e2e/online-sign-up: --tag sign-up",
      ".e2e/online-shared: --exclude-tag sign-up,create-sandbox,alone,last --grep Safe Connect",
      ".e2e/online-alone: --tag alone --workers 1 --grep Safe Connect",
      ".e2e/online-last: --tag last --workers 1"
    ])
  })

  test("deletes the account after Ctrl+C", () => {
    const { status, calls, left } =
      machine([], { INTERRUPTED: ".e2e/online-shared" })("online", "--domain", "example.com", "--new-account")
    assert.equal(status, 130)
    assert.deepEqual(groups(calls), [".e2e/online-sign-up", ".e2e/online-shared", ".e2e/online-last"])
    assert.deepEqual(left, [])
  })

  test("a second Ctrl+C stops that too, and leaves no file of the account", () => {
    const { status, left } =
      machine([], { INTERRUPTED: ".e2e/online-last" })("online", "--domain", "example.com", "--new-account")
    assert.equal(status, 130)
    assert.deepEqual(left, [])
  })

  test("creates no sandbox unless told to", () => {
    const { calls } = machine()("online", "--domain", "example.com", "--new-account")
    assert.ok(!calls.some((call) => call.startsWith(".e2e/online-create-sandbox")))
  })
})
