import { expect } from "e2e"
import { itemRow, openConsole, pick, sandboxRow, turnTo } from "../support/pages/console.ts"
import { openHome, sendFromHome, talkTo } from "../support/pages/home.ts"
import { openTasks, taskRow } from "../support/pages/tasks.ts"
import { test } from "../support/test.ts"

test("Add an assistant with its own model", { tags: ["alone"] }, async ({
  ai, app, assistants, browser, id, screen, tasks
}) => {
  const name = `Buddy-${id}`
  const dialog = screen.getByRole("dialog", "Configure AI Assistants")
  const card = browser.locator(".agent-card:not(.agent-card-add)").last()
  const saved = screen.getByText("AI assistants configured successfully.")
  const ownPlace = async () => (await assistants.list()).findIndex(({ display_name }) => display_name === name)
  await ai.script(id, [
    {
      tool: "cronjob_manage",
      arguments: { action: "create", name: `Trip ${id}`, schedule: "0 9 * * *", prompt: "Plan a trip" }
    },
    { text: "I plan your trips." }
  ])

  await test.step("add it in the console", async () => {
    await openConsole({ app, browser })
    await itemRow({ browser }, "AI Assistant").getByText("AI Assistant").tap()
    await turnTo({ browser, screen }, ".agent-card-add")
    await dialog.getByRole("button", "Add AI Assistant").tap()
    await card.getByRole("combobox").tap()
    await screen.getByRole("searchbox").fill(ai.connection)
    await expect(screen.getByRole("option")).toHaveCount(1)
    await expect(screen.getByRole("option")).toContainText("× 1")
    await screen.getByRole("option").tap()
    await card.getByRole("combobox").last().fill("mock-second")
    await card.getByPlaceholder("AI Assistant Name").fill("Trip planner!")
    await expect(dialog.getByRole("button", "Confirm")).toBeDisabled()
    await card.getByPlaceholder("AI Assistant Name").fill(name)
    await dialog.getByRole("button", "Confirm").tap()
    await expect(saved).toBeVisible({ timeout: 60_000 })
  })

  await test.step("see on its row which model it uses", async () => {
    await openConsole({ app, browser })
    await browser.locator("tr:has-text('AI Assistant') .model-provider-icon").nth(await ownPlace()).hover()
    await expect(screen.getByRole("tooltip")).toHaveText(`${name} · mock-second`)
  })

  await test.step("talk to it on the Home Page", async () => {
    await openHome({ app, screen })
    await talkTo({ browser, screen }, name)
    await sendFromHome({ screen }, `What do you do? [${id}]`)
    await expect(screen.getByText("I plan your trips.")).toBeVisible()
    const [request] = await ai.requests(id)
    expect(request!.model).toBe("mock-second")
    expect(request!.messages[0]!.content).toContain(name)
  })

  await test.step("pick it in Scheduled Tasks and mark its task as read", async () => {
    const profile = (await assistants.list()).find(({ display_name }) => display_name === name)!.id!
    const [task] = await tasks.list(id, profile)
    const row = taskRow({ screen }, `Trip ${id}`)
    await tasks.report(task!, { success: true, response: "Take the coast line." }, profile)
    await openTasks({ app })
    await expect(row).toBeHidden()
    await screen.getByRole("button", "Switch agent").tap()
    await screen.getByRole("menuitem", new RegExp(`^${name}`)).tap()
    await expect(row.getByRole("button", "Mark as read")).toBeVisible()
    await screen.getByRole("button", "Mark all as read").tap()
    await expect(row.getByRole("button", "Mark as unread")).toBeVisible()
  })

  await test.step("take its model away, then delete it", async () => {
    const own = `:nth-match(.agent-card, ${await ownPlace() + 1})`
    for (const button of [".p-select-clear-icon", ".agent-delete-badge"]) {
      await openConsole({ app, browser })
      await pick({ screen }, sandboxRow({ browser }), "Configure AI Assistants")
      await turnTo({ browser, screen }, own)
      await expect(browser.locator(`${own} input`).first()).toHaveValue(name)
      await browser.locator(`${own} ${button}`).tap()
      await dialog.getByRole("button", "Confirm").tap()
      await expect(saved).toBeVisible({ timeout: 60_000 })
      const left = (await assistants.list()).find(({ display_name }) => display_name === name)
      expect(left?.model_rid).toBe(button === ".p-select-clear-icon" ? null : undefined)
    }
  })
})
