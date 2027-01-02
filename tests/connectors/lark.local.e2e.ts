import { expect, secrets } from "e2e"
import { credential, needs } from "../support/credentials.ts"
import { call, platformState } from "../support/messaging.ts"
import { startConnection } from "../support/pages/connections.ts"
import { toggleConnection } from "../support/pages/console.ts"
import { test } from "../support/test.ts"

const SITES: Record<string, { label: string; url: string }> = {
  lark: { label: "Lark", url: "https://open.larksuite.com/open-apis" },
  feishu: { label: "飞书", url: "https://open.feishu.cn/open-apis" }
}

test("Refuse a made-up Lark app", { tags: ["alone"] }, async ({ app, browser, connections, id, screen }) => {
  await test.step("save an app with an ID in the right format", async () => {
    const dialog = await startConnection({ app, screen }, "Connectors", "飞书/Lark")
    await expect(dialog.getByRole("button", "飞书")).toHaveAttribute("aria-pressed", "true")
    await dialog.getByRole("button", "Lark").tap()
    await dialog.getByLabel("App ID").fill("made-up")
    await dialog.getByLabel("App Secret").fill(`secret-${id}`)
    await dialog.getByRole("button", "Connect").tap()
    await expect(dialog).toContainText("App ID format is invalid")
    await dialog.getByLabel("App ID").fill(`cli_${id.slice(2)}`)
    await dialog.getByRole("button", "Connect").tap()
    await expect(dialog).toBeHidden()
    await connections.nameNewest("connectors", id)
  })

  await test.step("let the assistant reach Lark, which refuses the app", async () => {
    await toggleConnection({ app, browser, screen }, "Connect Messaging App", id, "Default_Assistant")
    await expect.poll(() => platformState("feishu"), { timeout: 60_000 }).toMatch(/^retrying/)
  })
})

test("Connect Lark or Feishu", {
  tags: ["alone"],
  timeout: 300_000,
  ...needs("ims.lark.domain", "ims.lark.app_id", "ims.lark.app_secret", "ims.lark.sender_token", "ims.lark.chat_id")
}, async ({ ai, app, browser, connections, id, screen }) => {
  const { label, url } = SITES[credential("ims.lark.domain")]!
  const chat = credential("ims.lark.chat_id")
  const sender = `Bearer ${credential("ims.lark.sender_token")}`
  const { data: { open_id } } = await call("GET", `${url}/authen/v1/user_info`, sender)
  await ai.script(id, [{ text: `Hello from the assistant ${id}` }])

  await test.step("save the app and assign it", async () => {
    const dialog = await startConnection({ app, screen }, "Connectors", "飞书/Lark")
    await dialog.getByRole("button", label).tap()
    await dialog.getByLabel("App ID").fill(credential("ims.lark.app_id"))
    await dialog.getByLabel("App Secret").fill(secrets.get("ims.lark.app_secret"))
    await dialog.getByRole("button", "Advanced options").tap()
    await dialog.getByLabel("Let anyone use this bot").uncheck()
    await dialog.getByLabel(/Allowed Users/).fill(open_id)
    await dialog.getByRole("button", "Connect").tap()
    await expect(dialog).toBeHidden()
    await connections.nameNewest("connectors", id)
    await toggleConnection({ app, browser, screen }, "Connect Messaging App", id, "Default_Assistant")
    await expect.poll(() => platformState("feishu"), { timeout: 90_000 }).toBe("connected")
  })

  await test.step("mention it in the chat and get a reply", async () => {
    const { tenant_access_token } = await call("POST", `${url}/auth/v3/tenant_access_token/internal`, "", {
      app_id: credential("ims.lark.app_id"), app_secret: credential("ims.lark.app_secret")
    })
    const { bot } = await call("GET", `${url}/bot/v3/info`, `Bearer ${tenant_access_token}`)
    const text = `<at user_id="${bot.open_id}"></at> Hello [${id}]`
    await call("POST", `${url}/im/v1/messages?receive_id_type=chat_id`, sender, {
      receive_id: chat, msg_type: "text", content: JSON.stringify({ text })
    })
    await expect.poll(async () => {
      const query = new URLSearchParams({
        container_id_type: "chat", container_id: chat, sort_type: "ByCreateTimeDesc", page_size: "20"
      })
      const { data } = await call("GET", `${url}/im/v1/messages?${query}`, `Bearer ${tenant_access_token}`)
      return data.items.filter(({ sender }: any) => sender.sender_type === "app")
        .map(({ body }: any) => body.content).join("\n")
    }, { timeout: 90_000 }).toContain(`Hello from the assistant ${id}`)
  })
})
