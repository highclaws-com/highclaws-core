import assert from "node:assert/strict"
import { spawn } from "node:child_process"
import { once } from "node:events"
import { join } from "node:path"
import { text } from "node:stream/consumers"
import { after, before, describe, test } from "node:test"
import { credentialsFile, E2E, TESTS } from "./files.ts"
import { startSite } from "./sample/site.ts"

const TOKEN = "stand-in-token-123"

describe("a run with three workers", () => {
  let site: Awaited<ReturnType<typeof startSite>>
  before(async () => { site = await startSite("sample.test") })
  after(() => { site.server.closeAllConnections(); site.server.close() })

  async function run(command: string, args: string[]) {
    const child = spawn(command, args, {
      cwd: TESTS,
      stdio: ["ignore", "pipe", "inherit"],
      env: {
        ...process.env,
        E2E_TELEMETRY_DISABLED: "1",
        PLAYWRIGHT_BROWSERS_PATH: join(TESTS, ".browsers"),
        TEST_CREDENTIALS_FILE: credentialsFile(`ims:\n  discord:\n    bot_token: ${TOKEN}\n`),
        TEST_SAMPLE_SITE: `sample.test:${site.port}`
      }
    })
    const [output, [status]] = await Promise.all([text(child.stdout), once(child, "exit")])
    return { output, status }
  }
  const options = ["run", "--config", "metatest/sample/e2e.config.ts", "--output", ".e2e"]

  test("prints readable lines when its output goes to a file", async () => {
    const { output, status } = await run(E2E, options)
    const lines = output.split("\n")
    const at = (part: string) => {
      const index = lines.findIndex((line) => line.includes(part))
      assert.notEqual(index, -1, `no line with "${part}" in:\n${output}`)
      return index
    }
    assert.equal(status, 1)
    assert.match(lines[at("4 tests to run, 1 skipped")]!, /^\d\d:\d\d:\d\d  run /)
    const slowStep = at("alpha                 Slow page: wait for the index")
    const otherStep = at("beta                  Page on another host: open the sandbox address")
    assert.ok(slowStep < at("beta                  Page on another host: PASS"))
    assert.ok(otherStep < at("alpha                 Slow page: PASS"))
    at("Reply without a credential: SKIP  needs ims.slack.bot_token, ims.slack.channel_id in secrets/tests.yml")
    at("Missing heading: FAIL")
    at("3 passed, 1 failed, 1 skipped")
    assert.match(
      output,
      /^FAIL {2}beta\/other-host\.e2e\.ts:\d+ {2}Missing heading\n.*toBeVisible failed\n[\s\S]*^trace: .*trace\.md$/m
    )
    assert.match(
      output, /Skipped tests need these entries in .*tests\.yml:\nims\.slack\.bot_token\nims\.slack\.channel_id/
    )
  })

  test("never prints a secret", async () => {
    const { output } = await run(E2E, options)
    assert.ok(!output.includes(TOKEN))
    assert.match(output, /sent <secret:ims\.discord\.bot_token>/)
  })

  test("shows every worker in a terminal", async () => {
    const command = [E2E, ...options].map((part) => `'${part}'`).join(" ")
    const { output } = await run("script", ["--quiet", "--return", "--command", command, "/dev/null"])
    for (const title of ["Slow page", "Page on another host", "Reply with a credential"]) {
      assert.ok(output.includes(title), title)
    }
    assert.ok(!output.includes(TOKEN))
  })
})
