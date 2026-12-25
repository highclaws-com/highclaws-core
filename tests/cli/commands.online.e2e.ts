import { mkdtemp, rm, writeFile } from "node:fs/promises"
import { tmpdir } from "node:os"
import { join } from "node:path"
import { expect } from "e2e"
import { needsCli, withHc } from "../support/cli.ts"
import { address } from "../support/environment.ts"
import { needsAccount, test } from "../support/online.ts"

test("Use the account and the sandbox with hc", { timeout: 300_000, ...needsCli(), ...needsAccount() }, async ({
  api, app, browser, chats, files, id, sandbox, screen, worktree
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

    await test.step("find the sandbox", async () => {
      expect(await hc.run(["sandbox", "ls"])).toContain(sandbox.name)
      expect(await hc.run(["sandbox", "get-id", sandbox.name])).toBe(sandbox.id)
      expect(await hc.run(["sandbox", "get-host", sandbox.id])).toBe(sandbox.host)
      expect(await hc.run(["sandbox", "inspect", sandbox.id])).toContain(worktree)
      expect(await hc.run(["sandbox", "ls-agents", sandbox.id])).toContain("default")
    })

    await test.step("save and delete a messaging app", async () => {
      const list = () => hc.run(["connector", "ls", "ims"])
      try {
        await hc.run(
          ["connector", "new", "ims", "--provider", "Telegram", "--name", id, "--key", "bot_token"], `123456789:${id}`
        )
        const row = (await list()).split("\n").find((line) => line.includes(id))!
        await hc.run(["connector", "rm", "ims", row.trim().split(/\s+/)[0]!])
        expect(await list()).not.toContain(id)
      } finally {
        for (const { id: left, name } of (await api("GET", "/connectors/api/v1/connectors")).items) {
          if (name === id) await api("DELETE", `/connectors/api/v1/connectors/${left}`)
        }
      }
    })

    await test.step("copy a file with rsync", async () => {
      const folder = await mkdtemp(join(tmpdir(), "hc-files-"))
      try {
        const { mapped_ports, ProvisionProxy_result: { upstream_ip } } =
          (await api("GET", "/provision/api/v1/provisions?limit=100")).items
            .find(({ provision_id }: { provision_id: string }) => provision_id === sandbox.id)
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

    await test.step("log out", async () => {
      await hc.run(["auth", "logout"])
      const refused = await hc.run(["account", "plan"]).catch(({ message }) => message)
      expect(refused).toContain("not logged in")
    })
  })
})
