import { expect } from "e2e"
import { inSandbox } from "../support/containers.ts"
import { sandboxUrl } from "../support/environment.ts"
import { takeSnapshot } from "../support/pages/backups.ts"
import { itemRow, openConsole, pick } from "../support/pages/console.ts"
import { test } from "../support/test.ts"

const SNAPSHOTS = [
  { row: "AI Assistant", title: "Back Up Assistants", contains: "SOUL.md" },
  { row: "Browser", title: "Backup Logins", contains: "Default/Cookies" },
  { row: "Database", title: "Back Up Databases", contains: "db_" }
]

test("Snapshot assistants, browser logins and databases", { tags: ["alone"], timeout: 400_000 }, async ({
  api, app, browser, database, files, ownBackups, screen, tabs
}) => {
  await api("POST", `${sandboxUrl}/mgr/api/v1/db/${database}`)

  await test.step("change when assistants are backed up, and how many backups are kept", async () => {
    const settings = `${sandboxUrl}/mgr/api/v1/agents/auto-backup`
    const dialog = screen.getByRole("dialog", "Back Up Assistants")
    const automatic = dialog.getByLabel("Auto backup")
    const interval = dialog.getByLabel(/^Backup interval/)
    const kept = dialog.getByLabel(/^Max backups kept/)
    const open = async () => {
      await openConsole({ app, browser })
      await pick({ screen }, itemRow({ browser }, "AI Assistant"), "Back Up Assistants")
      await dialog.getByRole("button", "Advanced options").tap()
    }
    const snapshots = async () =>
      (await files.names("/")).filter((name) => name.startsWith("agents-profile.bkup.")).sort()
    const added = ["20200101", "20200102"].map((day) => `agents-profile.bkup.${day}-000000.zip`)
    const before = await api("GET", settings)
    try {
      await api("PUT", settings, { enabled: true, interval_hours: 6, retention: 3 })
      await open()
      for (const [field, value] of [[interval, "12"], [kept, "2"]] as const) {
        await field.fill(value)
        await field.press("Tab")
      }
      await expect.poll(() => api("GET", settings)).toEqual({ enabled: true, interval_hours: 12, retention: 2 })
      for (const name of added) await files.write(`/${name}`, "an old snapshot")
      added.push(await takeSnapshot(dialog))
      await expect.poll(async () => (await snapshots()).length).toBe(2)
      expect((await snapshots()).at(-1)).toBe(added.at(-1))
      await automatic.uncheck()
      await expect.poll(async () => (await api("GET", settings)).enabled).toBe(false)
      await open()
      await expect(automatic).not.toBeChecked()
      await expect(interval).toBeDisabled()
    } finally {
      await api("PUT", settings, before)
      const left = await snapshots()
      for (const name of added) if (left.includes(name)) await files.remove(`/${name}`)
    }
  })

  for (const { row, title, contains } of SNAPSHOTS) {
    await test.step(title, async () => {
      await openConsole({ app, browser })
      await pick({ screen }, itemRow({ browser }, row), title)
      const name = await takeSnapshot(screen.getByRole("dialog", title))
      const content = await inSandbox("sandbox_env", "unzip", "-l", `/worktrees/${name}`)
      await files.remove(`/${name}`)
      expect(content).toContain(contains)
    })
  }

  await tabs.ready()
})
