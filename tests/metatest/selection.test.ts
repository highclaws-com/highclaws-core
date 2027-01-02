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
const uid = { TEST_MODE: "online", TEST_UID: "5" }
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
    assert.deepEqual(names(running(list(uid))), ["auth/sign-in-providers", "ui_landing/public-pages"])
  })

  test("with --uid, nothing that changes the account runs", () => {
    const forNewAccounts = ({ tags }: Listed) =>
      tags.some((tag) => ["sign-up", "create-sandbox", "last"].includes(tag))
    const tests = running(list({ ...uid, TEST_CREDENTIALS_FILE: everyValue() }))
    const withoutHc = names(tests.filter((test) => !forNewAccounts(test)))
      .filter((name) => !["cli/commands", "rq_provision/safe-connect"].includes(name))
    assert.deepEqual(withoutHc, ["auth/sign-in-providers", "connectors/included-model", "ui_landing/public-pages"])
    assert.deepEqual(names(tests.filter(forNewAccounts)), ["auth/sign-up"])
  })

  test("with a new account, tests wait for the sign-up", () => {
    const tests = list({
      TEST_MODE: "online",
      TEST_NEW_ACCOUNT: "1",
      TEST_ACCOUNT_FILE: credentialsFile(""),
      TEST_CREDENTIALS_FILE: everyValue()
    })
    const { disposition, reason } = tests.find(({ title }) => title === "Delete the account")!
    assert.equal(disposition, "skip")
    assert.equal(reason, "needs the account that the sign-up test creates")
  })
})
