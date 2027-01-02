import { mkdtemp, rm, writeFile } from "node:fs/promises"
import { tmpdir } from "node:os"
import { join } from "node:path"
import { expect } from "e2e"
import { needsCli, withHc } from "../support/cli.ts"
import { address, token } from "../support/environment.ts"
import { needsAccount, needsSandbox, test } from "../support/online.ts"

test("Use the account with hc", { timeout: 300_000, ...needsCli(), ...needsAccount() }, async ({
  api, app, browser, id, screen
}) => {
  await withHc(async (hc) => {
    await test.step("log in through the browser", async () => {
      await app.open("/u/login?next=%2Fu%2Fcode")
      await screen.getByRole("button", "Copy code").tap()
      await expect(screen.getByRole("button", "Copied")).toBeVisible()
      const code = await browser.evaluate(() => navigator.clipboard.readText())
      expect(await hc.run(["auth", "login"], code)).toContain("/u/login?next=")
    })

    await test.step("read the account", async () => {
      const { email } = await api("GET", "/auth/profile")
      expect(await hc.run(["account", "plan"])).toContain(email)
      expect(JSON.parse(await hc.run(["account", "quota", "--json"]))).toBeTruthy()
    })

    await test.step("save and delete a messaging app", async () => {
      const list = () => hc.run(["connector", "ls", "ims"])
      const { id: connector } = JSON.parse(await hc.run([
        "connector", "new", "ims", "--provider", "Telegram", "--name", id, "--key", "bot_token", "--json"
      ], `123456789:${id}`))
      try {
        expect(await list()).toContain(id)
      } finally {
        await hc.run(["connector", "rm", "ims", String(connector)])
      }
      expect(await list()).not.toContain(id)
    })

    await test.step("log out", async () => {
      await hc.run(["auth", "logout"])
      const refused = await hc.run(["account", "plan"]).catch(({ message }) => message)
      expect(refused).toContain("not logged in")
    })
  })
})

test("Use the sandbox with hc", { timeout: 300_000, ...needsCli(), ...needsSandbox() }, async ({
  api, chats, files, id, sandbox, worktree
}) => {
  await withHc(async (hc) => {
    await hc.run(["auth", "login"], token)
    await test.step("find the sandbox", async () => {
      expect(await hc.run(["sandbox", "ls"])).toContain(sandbox.name)
      expect(await hc.run(["sandbox", "get-id", sandbox.name])).toBe(sandbox.id)
      expect(await hc.run(["sandbox", "get-host", sandbox.id])).toBe(sandbox.host)
      expect(await hc.run(["sandbox", "inspect", sandbox.id])).toContain(worktree)
      expect(await hc.run(["sandbox", "ls-agents", sandbox.id])).toContain("default")
    })

    await test.step("copy a file with rsync", async () => {
      const folder = await mkdtemp(join(tmpdir(), "hc-files-"))
      try {
        const { mapped_ports, ProvisionProxy_result: { upstream_ip } } =
          await api("GET", `/provision/api/v1/provision/${sandbox.id}`)
        await writeFile(join(folder, "note.txt"), id)
        const { token } = JSON.parse(await hc.run(["sandbox", "get-sync-token", sandbox.host]))
        await hc.run([
          "sync", "rsync", "-a", `${folder}/note.txt`,
          `rsync://rsync@${address ?? upstream_ip}:${mapped_ports.rsync}/data/${worktree}/`
        ], token)
        expect(String(await files.read(`/${worktree}/note.txt`))).toBe(id)
      } finally {
        await rm(folder, { recursive: true })
      }
    })

    await test.step("message the assistant", async () => {
      const answer = await hc.run(["sandbox", "msg", sandbox.host, `[${id}] Reply with only the word ready.`])
      expect(answer).toMatch(/ready/i)
    })
  })
})
