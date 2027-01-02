import assert from "node:assert/strict"
import { spawnSync } from "node:child_process"
import { readFileSync } from "node:fs"
import { join } from "node:path"
import { describe, test } from "node:test"
import { parse } from "yaml"
import { credentialsFile, E2E, TEMPLATE, TESTS } from "./files.ts"

interface Listed {
  file: string
  title: string
  tags: string[]
  disposition: "run" | "skip"
  reason?: string
}

function list(env: Record<string, string>): Listed[] {
  const { stdout, stderr } = spawnSync(E2E, ["list", "--config", "e2e.config.ts", "--reporter", "json"], {
    cwd: TESTS, encoding: "utf8", maxBuffer: 1e8,
    env: { ...process.env, E2E_TELEMETRY_DISABLED: "1", TEST_CREDENTIALS_FILE: TEMPLATE, ...env }
  })
  assert.ok(stdout, stderr)
  return JSON.parse(stdout).pairs
}

function everyValue(): string {
  const fill = (node: object): object => Object.fromEntries(Object.entries(node).map(([name, child]) =>
    [name, typeof child === "object" ? fill(child) : `value-of-${name}`]))
  const filled = fill(parse(readFileSync(TEMPLATE, "utf8"))) as Record<string, Record<string, any>>
  filled.ims!.lark.domain = "lark"
  filled.online!.login_code = `x.${Buffer.from(JSON.stringify({ uid: 5 })).toString("base64url")}.y`
  return credentialsFile(JSON.stringify(filled))
}

const local = {
  TEST_MODE: "local",
  TEST_DOMAIN: "example.com",
  TEST_ADDRESS: "192.0.2.1",
  TEST_SANDBOX: "sandbox",
  TEST_TOKEN: "local-token"
}
const online = { TEST_MODE: "online", TEST_ACCOUNT_FILE: "", TEST_SANDBOX_FILE: "" }
const running = (tests: Listed[]) => tests.filter(({ disposition }) => disposition === "run")
const skipped = (tests: Listed[]) => tests.filter(({ disposition }) => disposition === "skip")
const names = (tests: Listed[]) => [...new Set(tests.map(({ file }) => file.split(".")[0]!))].sort()

describe("local tests", () => {
  test("skip only for missing values, which they name, or when left out", () => {
    for (const { title, reason } of skipped(list(local))) {
      assert.match(reason!, /^needs [\w.-]+(, [\w.-]+)* in secrets\/tests\.yml$|^needs a current cli\/dist|^left out: /, title)
    }
  })

  test("all run once every value is set", () => {
    const blocked = skipped(list({ ...local, TEST_CREDENTIALS_FILE: everyValue() }))
    assert.deepEqual(blocked.filter(({ reason }) => !/^(needs a current cli\/dist|left out: )/.test(reason!)), [])
  })
})

describe("online tests", () => {
  test("without values, only pages that need no account run", () => {
    assert.deepEqual(names(running(list(online))), ["auth/sign-in-providers", "ui_landing/public-pages"])
  })

  test("cleanup skips deletion when sandbox creation returns no ID", () => {
    const setup = running(list({ ...online, TEST_CREDENTIALS_FILE: everyValue(), TEST_SANDBOX_FILE: credentialsFile("") }))
    assert.deepEqual(names(setup.filter(({ tags }) => tags.includes("last"))), [])
  })

  for (const newAccount of [false, true]) {
    for (const sandbox of [false, true]) {
      test(`online${newAccount ? " --new-account" : ""}${sandbox ? "" : " --no-sandbox"}`, () => {
        const tests = list({
          ...online,
          TEST_CREDENTIALS_FILE: everyValue(),
          TEST_ACCOUNT_FILE: newAccount ? credentialsFile(JSON.stringify({ token: "new-account-token" })) : "",
          TEST_SANDBOX_FILE: sandbox ? credentialsFile("new-sandbox") : ""
        })
        const files = names(running(tests))
        for (const file of ["auth/sign-up", "auth/change-email", "billing/delete-account"]) {
          assert.equal(files.includes(file), newAccount, file)
        }
        for (const file of ["rq_provision/create-sandbox", "connectors/included-model", "billing/spending-cap"]) {
          assert.equal(files.includes(file), sandbox, file)
        }
        assert.equal(files.includes("rq_provision/delete-sandbox"), !newAccount && sandbox)
        const cli = tests.filter(({ file }) => file.startsWith("cli/commands"))
        const enabled = (title: string) => cli.find((entry) => entry.title === title)?.disposition === "run"
        assert.equal(enabled("Use the sandbox with hc"), sandbox && enabled("Use the account with hc"))
      })
    }
  }

  test("with a new account, tests wait for the sign-up", () => {
    const tests = list({
      ...online,
      TEST_ACCOUNT_FILE: credentialsFile(""),
      TEST_CREDENTIALS_FILE: everyValue()
    })
    const { disposition, reason } = tests.find(({ title }) => title === "Delete the account")!
    assert.equal(disposition, "skip")
    assert.equal(reason, "needs the account that the sign-up test creates")
  })
})
