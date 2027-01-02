import { expect, secrets } from "e2e"
import { asAgent } from "../support/containers.ts"
import { credential, needs } from "../support/credentials.ts"
import { call, platformState, writeToHomeChannel } from "../support/messaging.ts"
import { startConnection } from "../support/pages/connections.ts"
import { toggleConnection } from "../support/pages/console.ts"
import { test } from "../support/test.ts"

const API = "https://slack.com/api"
const ANSWER_APPS = "platforms.slack.extra.allow_bots"

test("Refuse swapped Slack tokens", async ({ app, screen }) => {
  const dialog = await startConnection({ app, screen }, "Connectors", "Slack")
  await expect(dialog.getByLabel("Slack App Manifest")).toHaveValue(/"display_information"/)
  await dialog.getByLabel("Bot Token").fill("xapp-made-up")
  await dialog.getByLabel("App Token").fill("xoxb-made-up")
  await dialog.getByRole("button", "Connect").tap()
  await expect(dialog).toContainText("Bot Token format is invalid")
  await dialog.getByLabel("Bot Token").fill("xoxb-made-up")
  await dialog.getByRole("button", "Connect").tap()
  await expect(dialog).toContainText("App Token format is invalid")
})

test("Connect Slack", {
  tags: ["alone"],
  timeout: 300_000,
  ...needs("ims.slack.bot_token", "ims.slack.app_token", "ims.slack.sender_token", "ims.slack.channel_id")
}, async ({ ai, app, browser, connections, id, screen }) => {
  const channel = credential("ims.slack.channel_id")
  const sender = `Bearer ${credential("ims.slack.sender_token")}`
  const { user_id: bot } = await call("POST", `${API}/auth.test`, `Bearer ${credential("ims.slack.bot_token")}`)
  const { user_id: member } = await call("POST", `${API}/auth.test`, sender)
  await ai.script(id, [{ text: `Two plus two is four ${id}` }])
  await asAgent("hermes", "config", "set", ANSWER_APPS, "mentions")

  try {
    await test.step("save the app and assign it", async () => {
      const dialog = await startConnection({ app, screen }, "Connectors", "Slack")
      await dialog.getByLabel("Bot Token").fill(secrets.get("ims.slack.bot_token"))
      await dialog.getByLabel("App Token").fill(secrets.get("ims.slack.app_token"))
      await dialog.getByRole("button", "Advanced options").tap()
      await dialog.getByLabel("Let anyone use this bot").uncheck()
      await dialog.getByLabel(/Allowed Users/).fill(member)
      await dialog.getByLabel("Home Channel (optional)").fill(channel)
      await dialog.getByRole("button", "Connect").tap()
      await expect(dialog).toBeHidden()
      await connections.nameNewest("connectors", id)
      await toggleConnection({ app, browser, screen }, "Connect Messaging App", id, "Default_Assistant")
      await expect.poll(() => platformState("slack"), { timeout: 90_000 }).toBe("connected")
    })

    await test.step("mention it in the channel and get a reply", async () => {
      const { ts } = await call("POST", `${API}/chat.postMessage`, sender, {
        channel, text: `<@${bot}> What is two plus two? [${id}]`
      })
      await expect.poll(async () => {
        const { messages } = await call("GET", `${API}/conversations.replies?channel=${channel}&ts=${ts}`, sender)
        return messages.filter(({ user }: any) => user === bot).map(({ text }: any) => text)
      }, { timeout: 90_000 }).toContain(`Two plus two is four ${id}`)
    })

    await test.step("let the assistant write to the home channel", async () => {
      await writeToHomeChannel({ ai, app, screen }, "slack", `Soup is ready ${id}`, id)
      await expect.poll(async () => {
        const { messages } = await call("GET", `${API}/conversations.history?channel=${channel}&limit=20`, sender)
        return messages.filter(({ user }: any) => user === bot).map(({ text }: any) => text)
      }).toContain(`Soup is ready ${id}`)
    })
  } finally {
    await asAgent("hermes", "config", "unset", ANSWER_APPS)
  }
})
