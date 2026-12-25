import { expect } from "e2e"
import { openConsole, pick, sandboxRow } from "../support/pages/console.ts"
import { openTasks, taskRow } from "../support/pages/tasks.ts"
import { test } from "../support/test.ts"

test("Read the logs of a task", async ({ app, browser, id, screen, tasks }) => {
  const name = `Price watch ${id}`
  const dot = browser.locator(`tr:has-text("${name}") .p-badge`)
  const task = await tasks.create({ name, schedule: "0 9 * * *", prompt: "Check the price" })
  await tasks.report(task, { success: true, response: "The price is $12.", silent: false })
  await tasks.report(task, { success: true, response: "[SILENT]", silent: true })
  await tasks.report(task, { success: false, response: "", error: "The shop did not answer" })

  await test.step("notice unread logs in the console", async () => {
    await openConsole({ app, browser })
    await expect(browser.locator("tr[aria-level='1']:has-text('Ready') .p-badge")).toBeVisible()
    await pick({ screen }, sandboxRow({ browser }))
    await expect(browser.locator(".p-menubar-item, .p-tieredmenu-item").filter({ hasText: "Scheduled Tasks" })
      .getByText(/^\d+\+?$/)).toBeVisible()
  })

  await test.step("read a normal, a silent and a failed run", async () => {
    await openTasks({ app })
    await expect(dot).toBeVisible()
    await screen.getByRole("button", name).tap()
    await expect(browser.locator(".trigger-panel")).toHaveText(/^Prompt\s*Check the price$/)
    const logs = screen.getByRole("article")
    await expect(logs).toHaveCount(3)
    await expect(logs.nth(0)).toContainText("The price is $12.")
    await expect(logs.nth(1)).toContainText("Silent run")
    await logs.nth(2).getByRole("button").tap()
    await expect(logs.nth(2)).toContainText("The shop did not answer")
    await browser.keyboard.press("Escape")
  })

  await test.step("mark the task as unread and as read", async () => {
    const row = taskRow({ screen }, name)
    await expect(dot).toBeHidden()
    await row.getByRole("button", "Mark as unread").tap()
    await expect(dot).toBeVisible()
    await row.getByRole("button", "Mark as read").tap()
    await expect(row.getByRole("button", "Mark as unread")).toBeVisible()
    await expect(dot).toBeHidden()
  })
})
