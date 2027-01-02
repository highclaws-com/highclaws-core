import assert from "node:assert/strict"
import { spawnSync } from "node:child_process"
import { cpSync, existsSync, mkdirSync, readdirSync, readFileSync, writeFileSync } from "node:fs"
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
  "tests/node_modules/.bin/playwright-core": "",
  "tests/node_modules/.bin/e2e": `
    group=$5; shift 6
    echo "$group: $* | $TEST_MODE\${TEST_DOMAIN:+ $TEST_DOMAIN} \${TEST_SANDBOX:-no sandbox}" >> "$STATE/calls"
    [ -z "$TEST_ACCOUNT_FILE" ] || stat -c 'account file: mode %a' "$TEST_ACCOUNT_FILE" >> "$STATE/calls"
    if [ -n "$TEST_SANDBOX_FILE" ]; then
      if [ "$group" = .e2e/online-create-sandbox ]; then
        [ ! -s "$TEST_SANDBOX_FILE" ] || exit 2
        echo new-sandbox > "$TEST_SANDBOX_FILE"
      else
        cat "$TEST_SANDBOX_FILE" >> "$STATE/calls"
      fi
    fi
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
    [["online", "--uid", "5"], /Unknown option of online: --uid/]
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

describe("local", () => {
  test("runs every group with the selected filter on an existing sandbox", () => {
    const { status, calls } = machine(RUNNING)("local", "--", "--grep", "Search")
    assert.equal(status, 0)
    assert.deepEqual(calls, [
      "bootstrap.sh --set-local-trial-remaining",
      ".e2e/shared: --exclude-tag alone,last,billing --grep Search | local local.example old-sandbox",
      ".e2e/alone: --tag alone --workers 1 --grep Search | local local.example old-sandbox",
      ".e2e/last: --tag last --workers 1 --grep Search | local local.example old-sandbox"
    ])
  })

  test("sets up what is missing before running every group", () => {
    const { calls } = machine()("local")
    assert.deepEqual(calls.map((call) => call.split(" --")[0]), [
      "bootstrap.sh setup", "bootstrap.sh", "bootstrap.sh", "bootstrap.sh", ".e2e/shared:", ".e2e/alone:", ".e2e/last:"
    ])
    assert.deepEqual(calls.slice(1, 3), [
      "bootstrap.sh --prebuild-local-sandbox", "bootstrap.sh --provision-local-sandbox"
    ])
  })

  test("replaces the existing sandbox on rebuild", () => {
    const { calls } = machine(RUNNING)("local", "--rebuild")
    assert.deepEqual(calls.slice(0, 6), [
      "bootstrap.sh setup --force-update",
      "bootstrap.sh --reset-local-sandbox",
      "bootstrap.sh --prebuild-local-sandbox",
      "bootstrap.sh --provision-local-sandbox",
      "bootstrap.sh --set-local-trial-remaining",
      ".e2e/shared: --exclude-tag alone,last,billing | local local.example new-sandbox"
    ])
  })

  test("runs billing even with an existing sandbox and gives the mock plan back", () => {
    const { calls } = machine(RUNNING)("local", "--billing")
    assert.deepEqual(calls, [
      "bootstrap.sh setup --billing-test",
      ".e2e/billing: --tag billing --workers 1 | local local.example no sandbox",
      "bootstrap.sh setup"
    ])
  })

  test("runs every group and fails when one of them fails", () => {
    const { status, calls } = machine(RUNNING, { FAILING: ".e2e/shared" })("local")
    assert.equal(status, 1)
    assert.deepEqual(groups(calls), [".e2e/shared", ".e2e/alone", ".e2e/last"])
  })

  test("starts nothing more after Ctrl+C", () => {
    const { status, calls } = machine(RUNNING, { INTERRUPTED: ".e2e/shared" })("local")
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
  test("shares one temporary sandbox across the selected tests and cleanup", () => {
    const { status, calls, left } = machine()("online", "--", "--grep", "Safe Connect")
    assert.equal(status, 0)
    assert.deepEqual(calls, [
      ".e2e/online-create-sandbox: --tag create-sandbox | online no sandbox",
      ".e2e/online-shared: --exclude-tag sign-up,create-sandbox,alone,providers,last --grep Safe Connect | online no sandbox",
      "new-sandbox",
      ".e2e/online-alone: --tag alone --workers 1 --grep Safe Connect | online no sandbox",
      "new-sandbox",
      ".e2e/online-last: --tag last --workers 1 | online no sandbox",
      "new-sandbox"
    ])
    assert.deepEqual(left, [])
  })

  test("only runs cleanup if sandbox setup fails", () => {
    const { status, calls, left } = machine([], { FAILING: ".e2e/online-create-sandbox" })("online")
    assert.equal(status, 1)
    assert.deepEqual(groups(calls), [".e2e/online-create-sandbox", ".e2e/online-last"])
    assert.equal(calls.at(-1), "new-sandbox")
    assert.deepEqual(left, [])
  })

  test("cleans up the temporary sandbox after Ctrl+C", () => {
    const { status, calls, left } = machine([], { INTERRUPTED: ".e2e/online-shared" })("online")
    assert.equal(status, 130)
    assert.deepEqual(groups(calls), [".e2e/online-create-sandbox", ".e2e/online-shared", ".e2e/online-last"])
    assert.equal(calls.at(-1), "new-sandbox")
    assert.deepEqual(left, [])
  })

  test("creates an account first, deletes it last, and leaves no file of it", () => {
    const { calls, left } = machine()("online", "--new-account")
    assert.deepEqual(groups(calls), [
      ".e2e/online-sign-up", ".e2e/online-create-sandbox", ".e2e/online-shared", ".e2e/online-alone",
      ".e2e/online-providers", ".e2e/online-last"
    ])
    assert.equal(calls.filter((call) => call === "account file: mode 600").length, 6)
    assert.deepEqual(left, [])
  })

  test("creates and deletes the account whatever tests are chosen", () => {
    const { calls } = machine()("online", "--new-account", "--no-sandbox", "--", "--grep", "email")
    assert.deepEqual(calls.filter((call) => call.startsWith(".e2e/")).map((call) => call.split(" | ")[0]), [
      ".e2e/online-sign-up: --tag sign-up",
      ".e2e/online-shared: --exclude-tag sign-up,create-sandbox,alone,providers,last --grep email",
      ".e2e/online-alone: --tag alone --workers 1 --grep email",
      ".e2e/online-providers: --tag providers --workers 1 --grep email",
      ".e2e/online-last: --tag last --workers 1"
    ])
  })

  test("deletes the account after Ctrl+C", () => {
    const { status, calls, left } =
      machine([], { INTERRUPTED: ".e2e/online-shared" })("online", "--new-account", "--no-sandbox")
    assert.equal(status, 130)
    assert.deepEqual(groups(calls), [".e2e/online-sign-up", ".e2e/online-shared", ".e2e/online-last"])
    assert.deepEqual(left, [])
  })

  test("a second Ctrl+C stops that too, and leaves no file of the account", () => {
    const { status, left } =
      machine([], { INTERRUPTED: ".e2e/online-last" })("online", "--new-account", "--no-sandbox")
    assert.equal(status, 130)
    assert.deepEqual(left, [])
  })

  test("skips setup and cleanup with an existing account and --no-sandbox", () => {
    const { status, calls, left } = machine()("online", "--no-sandbox")
    assert.equal(status, 0)
    assert.deepEqual(groups(calls), [".e2e/online-shared", ".e2e/online-alone"])
    assert.deepEqual(left, [])
  })
})
