import { expect } from "e2e"
import { assistantProcess } from "../support/assistants.ts"
import { sandboxUrl } from "../support/environment.ts"
import { openConsole, pick, sandboxRow } from "../support/pages/console.ts"
import { test } from "../support/test.ts"

test("Set the timezone", { tags: ["alone"], timeout: 300_000 }, async ({
  api, app, browser, id, screen, tabs, tasks, website
}) => {
  const { timezone: before } = await api("GET", `${sandboxUrl}/mgr/api/v1/timezone`)
  let assistant = await assistantProcess()

  try {
    await test.step("pick a place", async () => {
      await openConsole({ app, browser })
      await pick({ screen }, sandboxRow({ browser }), "Scheduled Tasks", "Set Timezone")
      await expect(browser.locator("#sandbox_timezone_update")).toContainText(before)
      await browser.locator("#sandbox_timezone_update").tap()
      await screen.getByRole("searchbox").fill("Chatham")
      await screen.getByRole("option", "Pacific/Chatham").tap()
      await screen.getByRole("dialog", "Set Timezone").getByRole("button", "Confirm").tap()
      await expect(screen.getByText("Timezone updated.")).toBeVisible({ timeout: 90_000 })
      assistant = await assistantProcess(assistant)
    })

    await test.step("see a daily task run at that place's morning", async () => {
      const task = await tasks.create({ name: `Breakfast ${id}`, schedule: "0 9 * * *", prompt: "Good morning" })
      expect(task.next_run_at).toMatch(/T09:00:00\+1[23]:45$/)
    })

    await test.step("see websites get that timezone from the shared browser", async () => {
      await tabs.ready()
      await tabs.open(`${website.url}/${id}/red`)
      await expect.poll(async () => (await website.state(`/${id}/red`))?.timeZone).toBe("Pacific/Chatham")
    })
  } finally {
    await api("POST", `${sandboxUrl}/mgr/api/v1/reload/timezone`, { timezone: before })
    await assistantProcess(assistant)
    await tabs.ready()
  }
})
