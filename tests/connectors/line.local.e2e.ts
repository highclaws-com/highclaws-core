import { createHmac } from "node:crypto"
import { expect } from "e2e"
import { webhookState } from "../support/messaging.ts"
import { startConnection } from "../support/pages/connections.ts"
import { toggleConnection } from "../support/pages/console.ts"
import { test } from "../support/test.ts"
import { closeTunnel, openTunnel } from "../support/tunnel.ts"

const LISTENER = "http://127.0.0.1:8646"

test("Connect LINE", { tags: ["alone"], timeout: 240_000 }, async ({ ai, app, browser, connections, id, screen }) => {
  const secret = `secret-${id}`
  const user = `U${id.replace("t-", "")}`
  await ai.script(id, [{ text: "Hello from the assistant" }])

  await test.step("save the channel and assign it", async () => {
    const dialog = await startConnection({ app, screen }, "Connectors", "LINE")
    await dialog.getByLabel("Channel Access Token").fill(`token-${id}`)
    await dialog.getByLabel("Channel Secret").fill(secret)
    await dialog.getByRole("button", "Advanced options").tap()
    await dialog.getByLabel("Let anyone use this bot").uncheck()
    await dialog.getByLabel(/Allowed Users/).fill(user)
    await dialog.getByRole("button", "Connect").tap()
    await expect(dialog).toBeHidden()
    await connections.nameNewest("connectors", id)
    await toggleConnection({ app, browser, screen }, "Connect Messaging App", id, "Default_Assistant")
    const [saved] = await connections.list("connectors")
    expect((await connections.assigned("connectors")).default).toEqual([saved!.id])
  })

  try {
    const webhook = await test.step("give the webhook a public address", async () => {
      await expect.poll(webhookState, { timeout: 60_000 }).toBe("200")
      return `${await openTunnel(LISTENER, id)}/line/webhook`
    })

    await test.step("answer an allowed user, but no stranger and no forged message", async () => {
      const send = async (request: string, { from = user, key = secret } = {}) => {
        const body = JSON.stringify({
          destination: "bot",
          events: [{
            type: "message",
            webhookEventId: request,
            timestamp: Date.now(),
            replyToken: request,
            source: { type: "user", userId: from },
            message: { type: "text", id: String(Date.now()), text: `Hello [${request}]` }
          }]
        })
        const signature = createHmac("sha256", key).update(body).digest("base64")
        const answer = await fetch(webhook, { method: "POST", body, headers: { "x-line-signature": signature } })
        return answer.status
      }
      expect(await send(`${id}-2`, { key: "another secret" })).toBe(401)
      expect(await send(`${id}-3`, { from: "Ustranger" })).toBe(200)
      expect(await send(id)).toBe(200)
      await expect.poll(async () => (await ai.requests(id)).length, { timeout: 60_000 }).toBeGreaterThan(0)
      for (const refused of [`${id}-2`, `${id}-3`]) expect(await ai.requests(refused)).toEqual([])
    })
  } finally {
    await closeTunnel(LISTENER)
  }
})
