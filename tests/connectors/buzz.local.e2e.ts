import { execFile } from "node:child_process"
import { promisify } from "node:util"
import { expect, secrets } from "e2e"
import { sandboxContainer } from "../support/containers.ts"
import { credential, needs } from "../support/credentials.ts"
import { platformState, writeToHomeChannel } from "../support/messaging.ts"
import { startConnection } from "../support/pages/connections.ts"
import { toggleConnection } from "../support/pages/console.ts"
import { test } from "../support/test.ts"

const run = promisify(execFile)

test("Refuse a malformed Buzz invite", async ({ app, screen }) => {
  const dialog = await startConnection({ app, screen }, "Connectors", "Buzz")
  await expect(dialog.getByRole("link", "terms")).toHaveAttribute("href", "https://buzz.xyz/")
  await dialog.getByLabel("Invite URL").fill("https://made-up.communities.buzz.xyz/")
  await dialog.getByRole("button", "Connect").tap()
  await expect(dialog).toContainText("Invite URL format is invalid")
})

test("Connect Buzz", {
  tags: ["alone"],
  timeout: 300_000,
  ...needs("ims.buzz.invite_url", "ims.buzz.private_key", "ims.buzz.sender_private_key", "ims.buzz.channel_id")
}, async ({ ai, app, browser, connections, id, screen }) => {
  const channel = credential("ims.buzz.channel_id")
  const relay = new URL(credential("ims.buzz.invite_url")).origin
  await ai.script(id, [{ text: `Yes, I can see it. ${id}` }])

  const buzz = async (key: string, ...command: string[]) => {
    const { stdout } = await run("docker", [
      "exec", "-u", "agent", "-e", "BUZZ_RELAY_URL", "-e", "BUZZ_PRIVATE_KEY",
      await sandboxContainer("sandbox_env"), "buzz", ...command
    ], { env: { ...process.env, BUZZ_RELAY_URL: relay, BUZZ_PRIVATE_KEY: key } })
    return JSON.parse(stdout)
  }
  const [{ pubkey: bot }] = await buzz(credential("ims.buzz.private_key"), "users", "get")
  const sender = credential("ims.buzz.sender_private_key")
  const [{ pubkey: friend }] = await buzz(sender, "users", "get")
  const written = async () => {
    const messages = await buzz(sender, "messages", "get", "--channel", channel, "--limit", "20", "--kinds", "9,40003")
    return messages.filter(({ pubkey }: any) => pubkey === bot).map(({ content }: any) => content)
  }

  await test.step("save the invite and assign it", async () => {
    const dialog = await startConnection({ app, screen }, "Connectors", "Buzz")
    await dialog.getByLabel("Invite URL").fill(secrets.get("ims.buzz.invite_url"))
    await dialog.getByRole("button", "Advanced options").tap()
    await dialog.getByLabel(/Nostr Private Key/).fill(secrets.get("ims.buzz.private_key"))
    await dialog.getByLabel("Let anyone use this bot").uncheck()
    await dialog.getByLabel(/Allowed Users/).fill(friend)
    await dialog.getByLabel(/Watched Channels/).fill(channel)
    await dialog.getByRole("button", "Connect").tap()
    await expect(dialog).toBeHidden({ timeout: 60_000 })
    await connections.nameNewest("connectors", id)
    await toggleConnection({ app, browser, screen }, "Connect Messaging App", id, "Default_Assistant")
    await expect.poll(() => platformState("buzz"), { timeout: 90_000 }).toBe("connected")
  })

  await test.step("mention it in the channel and get a reply", async () => {
    await buzz(
      sender, "messages", "send", "--channel", channel, "--mention", bot,
      "--content", `Can you see this channel? [${id}]`
    )
    await expect.poll(written, { timeout: 90_000 }).toContain(`Yes, I can see it. ${id}`)
  })

  await test.step("let the assistant write to the home channel, which is the first watched one", async () => {
    await writeToHomeChannel({ ai, app, screen }, "buzz", `Soup is ready ${id}`, id)
    await expect.poll(written).toContain(`Soup is ready ${id}`)
  })
})
