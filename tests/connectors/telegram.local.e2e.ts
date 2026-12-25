import { expect } from "e2e"
import { writeToHomeChannel } from "../support/messaging.ts"
import { startConnection } from "../support/pages/connections.ts"
import { toggleConnection } from "../support/pages/console.ts"
import { test } from "../support/test.ts"

test("Connect Telegram", { tags: ["alone"] }, async ({
  ai, app, browser, connections, id, screen, telegram
}) => {
  const bot = `123456789:${id}`
  const [owner, friend, stranger, group] = [501, 502, 503, -504]
  await ai.script(id, [{ text: "It is Thursday" }])
  await ai.script(`${id}-2`, [{ text: "I should not answer" }])
  await ai.script(`${id}-3`, [{ text: "Dinner is at seven" }])
  await ai.script(`${id}-4`, [{ text: "Lunch is at noon" }])

  await test.step("save a private bot", async () => {
    const dialog = await startConnection({ app, screen }, "Connectors", "Telegram")
    await dialog.getByLabel("Bot Token").fill("not-a-token")
    await dialog.getByRole("button", "Connect").tap()
    await expect(dialog).toContainText("Bot Token format is invalid")
    await dialog.getByLabel("Bot Token").fill(bot)
    await dialog.getByRole("button", "Advanced options").tap()
    await dialog.getByLabel("Let anyone use this bot").uncheck()
    await dialog.getByLabel(/Allowed Users/).fill(`${owner},${friend}`)
    await dialog.getByLabel("Home Channel (optional)").fill(String(friend))
    await dialog.getByLabel(/^Home Channel Name/).fill("Family")
    await dialog.getByRole("button", "Connect").tap()
    await expect(dialog).toBeHidden()
    await connections.nameNewest("connectors", id)
  })

  await test.step("assign it to the assistant", () =>
    toggleConnection({ app, browser, screen }, "Connect Messaging App", id, "Default_Assistant"))

  await test.step("get replies as someone on the list", async () => {
    await telegram.write(bot, stranger, `What day is it? [${id}-2]`)
    for (const user of [owner, friend]) {
      await telegram.write(bot, user, `What day is it? [${id}]`)
      await expect.poll(() => telegram.sent(bot, user), { timeout: 60_000 }).toContain("It is Thursday")
    }
    expect(await telegram.sent(bot, stranger)).toEqual([])
  })

  await test.step("get replies in a group, to a mention and to a reply", async () => {
    await telegram.write(bot, stranger, `@test_bot When is dinner? [${id}-2]`, { chat: group })
    await telegram.write(bot, owner, `@test_bot When is dinner? [${id}-3]`, { chat: group })
    await expect.poll(() => telegram.sent(bot, group), { timeout: 60_000 }).toEqual(["Dinner is at seven"])
    await telegram.write(bot, friend, `And lunch? [${id}-4]`, { chat: group, reply: true })
    await expect.poll(() => telegram.sent(bot, group), { timeout: 60_000 }).toContain("Lunch is at noon")
  })

  await test.step("let the assistant write to the home channel, which it knows by name", async () => {
    await writeToHomeChannel({ ai, app, screen }, "telegram", `Soup is ready ${id}`, id)
    await expect.poll(() => telegram.sent(bot, friend)).toContain(`Soup is ready ${id}`)
    expect((await ai.requests(id))[0]!.messages[0]!.content).toContain('Home channel ("Family")')
  })
})
