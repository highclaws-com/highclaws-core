import { expect } from "e2e"
import { openConsole, pick, sandboxRow } from "../support/pages/console.ts"
import { openHome, sendFromHome } from "../support/pages/home.ts"
import { taskRow, untilCompleted } from "../support/pages/tasks.ts"
import { test } from "../support/test.ts"

test("Run a task once", { timeout: 240_000 }, async ({ ai, app, browser, id, screen, tasks }) => {
  const name = `Evening reminder ${id}`
  await ai.script(id, [
    {
      tool: "cronjob_manage",
      arguments: { action: "create", name, schedule: "in 1m", prompt: `Dinner ideas [${id}-run]` }
    },
    { text: "I will remind you in a minute." }
  ])
  await ai.script(`${id}-run`, [{ text: "Soup, pasta or salad." }])

  await test.step("ask the assistant for a reminder", async () => {
    await openHome({ app, screen })
    await sendFromHome({ screen }, `Remind me in one minute [${id}]`)
    await expect(screen.getByText("I will remind you in a minute.")).toBeVisible()
    expect(await tasks.list(name)).toHaveLength(1)
  })

  await test.step("find the task in the console's list", async () => {
    await openConsole({ app, browser })
    await browser.waitForPopup(() =>
      pick({ screen }, sandboxRow({ browser }), "Scheduled Tasks", "View & Manage"))
    await expect(taskRow({ screen }, name)).toContainText("Scheduled")
  })

  await test.step("wait until it is due", () =>
    expect.poll(async () => (await ai.requests(`${id}-run`)).length, { timeout: 150_000 }).toBe(1))

  await test.step("read the result", async () => {
    await untilCompleted({ screen }, name)
    await screen.getByRole("button", name).tap()
    await expect(screen.getByRole("article").filter({ hasText: "Run Result" })).toContainText("Soup, pasta or salad.")
    await browser.keyboard.press("Escape")
  })

  await test.step("find that it cannot be resumed", async () => {
    await taskRow({ screen }, name).getByRole("button", "More actions").tap()
    await expect(browser.locator(".popover-menu-item").filter({ hasText: "Resume task" }))
      .toHaveAttribute("style", /pointer-events: none/)
    await browser.keyboard.press("Escape")
  })

  await test.step("leave it out of the list of active tasks", async () => {
    await screen.getByRole("switch").tap()
    await expect(taskRow({ screen }, name)).toBeHidden()
    await screen.getByRole("switch").tap()
    await expect(taskRow({ screen }, name)).toContainText("Completed")
  })
})
