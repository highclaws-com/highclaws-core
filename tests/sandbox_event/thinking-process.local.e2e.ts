import { expect } from "e2e"
import { openTasks, untilCompleted } from "../support/pages/tasks.ts"
import { test } from "../support/test.ts"

test("Follow how the assistant worked on a task", { timeout: 240_000 }, async ({
  ai, app, browser, id, screen, tasks
}) => {
  const name = `Disk check ${id}`
  await ai.script(id, [{ tool: "terminal", arguments: { command: "df -h /worktrees" } }, { text: "Plenty of space." }])
  await tasks.create({ name, schedule: "in 1m", prompt: `Check the disk [${id}]` })

  await test.step("wait until it has run", () =>
    expect.poll(async () => (await ai.requests(id)).length, { timeout: 150_000 }).toBe(2))

  await test.step("find the tool it used under Thinking process", async () => {
    const log = screen.getByRole("article").filter({ hasText: "Thinking process" })
    await openTasks({ app })
    await untilCompleted({ screen }, name)
    await screen.getByRole("button", name).tap()
    await expect(log).toBeVisible()
    await browser.locator(".tool-bubble:has-text('Tool usage') button").tap()
    await expect(log).toContainText("df -h /worktrees")
  })
})
