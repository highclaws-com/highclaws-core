import { expect } from "e2e"
import { startConnection } from "../support/pages/connections.ts"
import { toggleConnection } from "../support/pages/console.ts"
import { openHome, sendFromHome } from "../support/pages/home.ts"
import { openTasks, untilCompleted } from "../support/pages/tasks.ts"
import { test } from "../support/test.ts"

test("Send a task's result to a messaging app", { tags: ["alone"], timeout: 300_000 }, async ({
  ai, app, browser, connections, id, screen, tasks, telegram
}) => {
  const bot = `123456789:${id}`
  const [owner, group] = [501, -502]
  const schedule = (name: string, request: string, options = {}) => ({
    tool: "cronjob_manage",
    arguments: {
      action: "create", name: `${name} ${id}`, schedule: "in 1m", prompt: `${name} [${request}]`, ...options
    }
  })
  await ai.script(id, [
    schedule("Dinner ideas", `${id}-dinner`, { deliver: "telegram" }),
    schedule("Price watch", `${id}-price`, { deliver: "telegram" }),
    { text: "You will get them in Telegram." }
  ])
  await ai.script(`${id}-2`, [schedule("Stretch", `${id}-stretch`), { text: "I will tell you here." }])
  await ai.script(`${id}-dinner`, [{ text: "Soup, pasta or salad" }])
  await ai.script(`${id}-price`, [{ text: "[SILENT]" }])
  await ai.script(`${id}-stretch`, [{ text: "Time to stretch" }])

  await test.step("connect a bot, whose only user also gets the scheduled messages", async () => {
    const dialog = await startConnection({ app, screen }, "Connectors", "Telegram")
    await dialog.getByLabel("Bot Token").fill(bot)
    await dialog.getByRole("button", "Advanced options").tap()
    await dialog.getByLabel("Let anyone use this bot").uncheck()
    await dialog.getByLabel(/Allowed Users/).fill(String(owner))
    await dialog.getByRole("button", "Connect").tap()
    await expect(dialog).toBeHidden()
    await connections.nameNewest("connectors", id)
    await toggleConnection({ app, browser, screen }, "Connect Messaging App", id, "Default_Assistant")
  })

  await test.step("ask on the Home Page for tasks that report there", async () => {
    await openHome({ app, screen })
    await sendFromHome({ screen }, `Send dinner ideas and price drops to my Telegram [${id}]`)
    await expect(screen.getByText("You will get them in Telegram.")).toBeVisible({ timeout: 60_000 })
  })

  await test.step("ask in a group for a task that reports back to it", async () => {
    await telegram.write(bot, owner, `@test_bot Remind us here to stretch [${id}-2]`, { chat: group })
    await expect.poll(() => telegram.sent(bot, group), { timeout: 60_000 }).toContain("I will tell you here.")
    expect(await tasks.list(id)).toHaveLength(3)
  })

  await test.step("get each result in the right chat", async () => {
    await expect.poll(() => telegram.sent(bot, owner), { timeout: 150_000 }).toContain("Soup, pasta or salad")
    await expect.poll(() => telegram.sent(bot, group), { timeout: 60_000 }).toContain("Time to stretch")
  })

  await test.step("find a run without news in the list, but not in Telegram", async () => {
    await openTasks({ app })
    await untilCompleted({ screen }, `Price watch ${id}`)
    await screen.getByRole("button", `Price watch ${id}`).tap()
    await expect(screen.getByRole("article").filter({ hasText: "Run Result" })).toContainText("Silent run")
    expect(await telegram.sent(bot, owner)).toEqual(["Soup, pasta or salad"])
  })
})
