import { expect, secrets } from "e2e"
import { credential, needs } from "../support/credentials.ts"
import { call, platformState, writeToHomeChannel } from "../support/messaging.ts"
import { startConnection } from "../support/pages/connections.ts"
import { toggleConnection } from "../support/pages/console.ts"
import { test } from "../support/test.ts"

const API = "https://discord.com/api/v10"

test("Refuse a malformed Discord user ID", async ({ app, screen }) => {
  const dialog = await startConnection({ app, screen }, "Connectors", "Discord")
  await dialog.getByLabel("Bot Token").fill("made-up-token")
  await dialog.getByRole("button", "Advanced options").tap()
  await dialog.getByLabel("Let anyone use this bot").uncheck()
  await dialog.getByLabel(/Allowed Users/).fill("someone")
  await dialog.getByRole("button", "Connect").tap()
  await expect(dialog).toContainText("Allowed Users format is invalid")
})

test("Connect Discord", {
  tags: ["alone"],
  timeout: 300_000,
  ...needs("ims.discord.bot_token", "ims.discord.sender_token", "ims.discord.channel_id")
}, async ({ ai, app, browser, connections, id, screen }) => {
  const messages = `${API}/channels/${credential("ims.discord.channel_id")}/messages`
  const sender = `Bot ${credential("ims.discord.sender_token")}`
  await ai.script(id, [{ text: `Yes, I can see it. ${id}` }])

  await test.step("save the bot and assign it", async () => {
    const dialog = await startConnection({ app, screen }, "Connectors", "Discord")
    await dialog.getByLabel("Bot Token").fill(secrets.get("ims.discord.bot_token"))
    await dialog.getByRole("button", "Advanced options").tap()
    await dialog.getByLabel(/Allowed Channels/).fill(credential("ims.discord.channel_id"))
    await dialog.getByLabel("Home Channel (optional)").fill(credential("ims.discord.channel_id"))
    await dialog.getByRole("button", "Connect").tap()
    await expect(dialog).toBeHidden()
    await connections.nameNewest("connectors", id)
    await toggleConnection({ app, browser, screen }, "Connect Messaging App", id, "Default_Assistant")
    await expect.poll(() => platformState("discord"), { timeout: 90_000 }).toBe("connected")
  })

  await test.step("mention it in the channel and get a reply", async () => {
    const bot = await call("GET", `${API}/users/@me`, `Bot ${credential("ims.discord.bot_token")}`)
    const question = await call("POST", messages, sender, { content: `<@${bot.id}> Can you see this message? [${id}]` })
    await expect.poll(async () => {
      const later = await call("GET", `${messages}?after=${question.id}`, sender)
      return later.filter(({ author }: any) => author.id === bot.id).map(({ content }: any) => content)
    }, { timeout: 90_000 }).toContain(`Yes, I can see it. ${id}`)
  })

  await test.step("let the assistant write to the home channel", async () => {
    await writeToHomeChannel({ ai, app, screen }, "discord", `Soup is ready ${id}`, id)
    await expect.poll(async () => (await call("GET", `${messages}?limit=20`, sender))
      .map(({ content }: any) => content)).toContain(`Soup is ready ${id}`)
  })
})
