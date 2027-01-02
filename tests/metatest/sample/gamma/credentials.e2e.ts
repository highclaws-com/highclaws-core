import { expect, secrets } from "e2e"
import { test } from "@e2e-dev/web"
import { credential, needs } from "../../../support/credentials.ts"

test("Reply without a credential", needs("ims.slack.bot_token", "ims.slack.channel_id"), () => {
  throw new Error("this must not run")
})

test("Reply with a credential", needs("ims.discord.bot_token"), async ({ app, screen }) => {
  await test.step(`type ${credential("ims.discord.bot_token")}`, async () => {
    await app.open("/")
    await screen.getByLabel("Token").fill(secrets.get("ims.discord.bot_token"))
  })
  console.log(`sent ${credential("ims.discord.bot_token")}`)
  await expect(screen.getByLabel("Token")).toBeVisible()
})
