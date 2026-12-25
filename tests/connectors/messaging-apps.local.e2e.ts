import { expect } from "e2e"
import { ownSandbox } from "../support/assistants.ts"
import { webhookState } from "../support/messaging.ts"
import { connectionRow, renameConnection, startConnection } from "../support/pages/connections.ts"
import {
  confirm, connectionPicker, openConsole, pick, sandboxRow, toggleConnection
} from "../support/pages/console.ts"
import { test } from "../support/test.ts"

test("Save, move and remove messaging apps", { tags: ["alone"], timeout: 360_000 }, async ({
  ai, api, app, assistants, browser, id, screen, telegram
}) => {
  const [bot, otherBot] = [`123456789:${id}`, `987654321:${id}`]
  const [name, newName] = [`bot-${id}`, `moved-${id}`]
  const buddy = await assistants.add(`Buddy-${id}`)
  await telegram.serve(buddy.id!)

  const save = (provider: string, name: string, key: object) =>
    api("POST", "/connectors/api/v1/connectors", {
      name, provider, auth_method: "token", key: { ...key, allow_all_users: "true" }
    })
  const assign = (names: string | string[], assistants: string | string[]) =>
    toggleConnection({ app, browser, screen }, "Connect Messaging App", names, assistants)
  const askInTelegram = async (bot: string, request: string) => {
    await ai.script(request, [{ text: `Answer to ${request}` }])
    await telegram.write(bot, 501, `Who are you? [${request}]`)
    await expect.poll(() => telegram.sent(bot, 501), { timeout: 60_000 }).toContain(`Answer to ${request}`)
    return (await ai.requests(request))[0]!.messages[0]!.content
  }

  await test.step("save and name it", async () => {
    const dialog = await startConnection({ app, screen }, "Connectors", "Telegram")
    await dialog.getByLabel("Bot Token").fill(bot)
    await dialog.getByRole("button", "Connect").tap()
    await expect(dialog).toBeHidden()
    await renameConnection({ browser, screen }, "Telegram", name)
  })

  await test.step("connect the default assistant to it and to LINE at once", async () => {
    await save("Line", `line-${id}`, { channel_access_token: `token-${id}`, channel_secret: `secret-${id}` })
    await assign([name, `line-${id}`], "Default_Assistant")
    expect(await askInTelegram(bot, id)).not.toContain(buddy.display_name!)
    await expect.poll(webhookState, { timeout: 60_000 }).toBe("200")
  })

  await test.step("see where it is used, and rename it without cutting it off", async () => {
    await app.open("/console/connectors?tab=Connectors")
    await expect(connectionRow({ screen }, name)).toContainText((await ownSandbox(api)).name)
    await renameConnection({ browser, screen }, name, newName)
    await askInTelegram(bot, `${id}-2`)
  })

  await test.step("move it to the second assistant", async () => {
    await openConsole({ app, browser })
    await pick({ screen }, sandboxRow({ browser }), "Connect Messaging App")
    await (await connectionPicker({ browser, screen }, buddy.display_name!)).tap()
    await expect(screen.getByRole("option", newName)).toBeDisabled()
    await assign(newName, ["Default_Assistant", buddy.display_name!])
    expect(await askInTelegram(bot, `${id}-3`)).toContain(buddy.display_name!)
  })

  await test.step("connect the default assistant to another bot at the same time", async () => {
    await save("Telegram", `other-${id}`, { bot_token: otherBot })
    await assign(`other-${id}`, "Default_Assistant")
    expect(await askInTelegram(otherBot, `${id}-4`)).not.toContain(buddy.display_name!)
    expect(await askInTelegram(bot, `${id}-5`)).toContain(buddy.display_name!)
  })

  await test.step("remove it, so that nobody answers there, and delete the saved entry", async () => {
    await assign(newName, buddy.display_name!)
    await telegram.write(bot, 501, `Are you still there? [${id}-6]`)
    await askInTelegram(otherBot, `${id}-7`)
    await app.open("/console/connectors?tab=Connectors")
    await pick({ screen }, connectionRow({ screen }, newName), "Delete")
    await confirm({ screen }, "Delete Connector")
    await expect(connectionRow({ screen }, newName)).toBeHidden()
    expect(await ai.requests(`${id}-6`)).toEqual([])
  })
})
