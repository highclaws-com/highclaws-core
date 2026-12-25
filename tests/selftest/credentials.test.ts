import assert from "node:assert/strict"
import { spawnSync } from "node:child_process"
import { join } from "node:path"
import { describe, test } from "node:test"
import { credentialsFile, TEMPLATE, TESTS } from "./files.ts"

function node(args: string[], env: Record<string, string>) {
  return spawnSync("node", args, { cwd: TESTS, encoding: "utf8", env: { ...process.env, ...env } })
}

function evaluate(file: string, expression: string, env: Record<string, string>) {
  const { status, stdout, stderr } = node(["--input-type=module", "--eval", `
    import * as module from ${JSON.stringify(join(TESTS, "support", file))}
    console.log(JSON.stringify(module.${expression}) ?? "undefined")`], env)
  return { status, value: stdout.trim(), stderr }
}

function loginCode(uid: number): string {
  return `x.${Buffer.from(JSON.stringify({ iss: "gateway-auth", uid })).toString("base64url")}.y`
}

describe("secrets/tests.yml", () => {
  test("lists entries without their values", () => {
    const file = credentialsFile("discord:\n  bot_token: very-secret\n  sender_token: <a placeholder>\n")
    const { stdout } = node(["support/credentials.ts"], { TEST_CREDENTIALS_FILE: file })
    assert.match(stdout, /^discord\.bot_token +set$/m)
    assert.match(stdout, /^discord\.sender_token +missing$/m)
    assert.match(stdout, /^slack\.bot_token +missing$/m)
    assert.doesNotMatch(stdout, /very-secret/)
  })

  test("counts the template's placeholders as missing", () => {
    assert.doesNotMatch(node(["support/credentials.ts"], { TEST_CREDENTIALS_FILE: TEMPLATE }).stdout, / set$/m)
  })

  test("names what a skipped test needs", () => {
    const { value } = evaluate("credentials.ts", `needs("discord.bot_token", "discord.channel_id")`, {
      TEST_CREDENTIALS_FILE: credentialsFile("discord:\n  bot_token: x\n")
    })
    assert.deepEqual(JSON.parse(value), { skip: "needs discord.channel_id in secrets/tests.yml" })
  })

  test("keeps every digit of a long number", () => {
    const { value } = evaluate("credentials.ts", `credential("discord.channel_id")`, {
      TEST_CREDENTIALS_FILE: credentialsFile("discord:\n  channel_id: 1234567890123456789\n")
    })
    assert.equal(value, '"1234567890123456789"')
  })

  test("hides secrets in reports, but not other values", () => {
    const { value } = evaluate("credentials.ts", "secretValues", {
      TEST_CREDENTIALS_FILE: credentialsFile("lark:\n  domain: lark\n  app_secret: very-secret\n")
    })
    assert.deepEqual(JSON.parse(value), { "lark.app_secret": "very-secret" })
  })

  test("refuses a value for an entry it does not know", () => {
    const size = (text: string) => evaluate("credentials.ts", "credentials.size", {
      TEST_CREDENTIALS_FILE: credentialsFile(`discrod:\n  bot_token: ${text}\n`)
    })
    const { status, stderr } = size("x")
    assert.notEqual(status, 0)
    assert.match(stderr, /discrod\.bot_token is not an entry of/)
    assert.equal(size("<a placeholder>").value, "0")
  })
})

describe("the account of online tests", () => {
  const online = { TEST_MODE: "online", TEST_DOMAIN: "example.com" }
  const TEST_CREDENTIALS_FILE = credentialsFile(`online:\n  login_code: ${loginCode(5)}\n`)

  test("uses the login code of the given uid", () => {
    const { value } = evaluate("environment.ts", "token", { ...online, TEST_UID: "5", TEST_CREDENTIALS_FILE })
    assert.equal(JSON.parse(value), loginCode(5))
  })

  test("refuses the login code of another uid", () => {
    const { status, stderr } = evaluate("environment.ts", "token", { ...online, TEST_UID: "6", TEST_CREDENTIALS_FILE })
    assert.notEqual(status, 0)
    assert.match(stderr, /belongs to uid 5, not to uid 6/)
  })

  test("never takes the login code for a new account", () => {
    const empty = {
      ...online, TEST_UID: "", TEST_NEW_ACCOUNT: "1", TEST_ACCOUNT_FILE: credentialsFile(""), TEST_CREDENTIALS_FILE
    }
    assert.equal(evaluate("environment.ts", "token", empty).value, "undefined")
    const TEST_ACCOUNT_FILE = credentialsFile(JSON.stringify({ email: "a@b.c", password: "p", token: "new" }))
    assert.equal(evaluate("environment.ts", "token", { ...empty, TEST_ACCOUNT_FILE }).value, '"new"')
  })
})
