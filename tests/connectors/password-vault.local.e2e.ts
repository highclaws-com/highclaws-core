import { expect } from "e2e"
import { sandboxUrl } from "../support/environment.ts"
import { connectionRow, renameConnection, startConnection } from "../support/pages/connections.ts"
import { confirm, openConsole, pick, sandboxRow, toggleConnection } from "../support/pages/console.ts"
import { openHome, sendFromHome } from "../support/pages/home.ts"
import { test } from "../support/test.ts"

const LIST_VAULTS = "curl -s 'http://sandbox_mgr:8000/api/v1/passwords?profile=default'"

test("Grant and revoke a password vault", { tags: ["alone"], timeout: 240_000 }, async ({
  ai, api, app, assistants, browser, connections, id, screen
}) => {
  const token = `ops_made-up-token-of-${id}`
  const { id: buddy, display_name: buddyName } = await assistants.add(`Buddy-${id}`)
  const toggle = (assistants: string | string[]) =>
    toggleConnection({ app, browser, screen }, "Grant Vault Access", id, assistants)
  const vaultsOfBuddy = async () =>
    (await api("GET", `${sandboxUrl}/mgr/api/v1/passwords?profile=${buddy}`)).items
      .map(({ provider }: { provider: string }) => provider)
  const vaults = async (request: string) => {
    await ai.script(request, [{ tool: "terminal", arguments: { command: LIST_VAULTS } }, { text: `Done ${request}` }])
    await openHome({ app, screen })
    await sendFromHome({ screen }, `Which vaults can you use? [${request}]`)
    await expect(screen.getByText(`Done ${request}`)).toBeVisible({ timeout: 60_000 })
    return (await ai.requests(request)).at(-1)!.messages.at(-1)!.content
  }

  await test.step("save the vault and rename it", async () => {
    const dialog = await startConnection({ app, screen }, "Passwords", "1Password")
    await dialog.getByLabel("Service Account Token").fill("made-up")
    await dialog.getByRole("button", "Connect").tap()
    await expect(dialog).toContainText("Service Account Token format is invalid")
    await dialog.getByLabel("Service Account Token").fill(token)
    await dialog.getByRole("button", "Connect").tap()
    await expect(dialog).toBeHidden()
    await renameConnection({ browser, screen }, "OnePassword", id)
    await expect(connectionRow({ screen }, id)).toContainText(`${token.slice(0, 6)}...${token.slice(-6)}`)
    await expect(connectionRow({ screen }, id)).not.toContainText(token)
  })

  await test.step("grant it to one assistant only", async () => {
    await toggle("Default_Assistant")
    const answer = await vaults(id)
    expect(answer).toContain("OnePassword")
    expect(answer).not.toContain(token)
    expect(await vaultsOfBuddy()).toEqual([])
  })

  await test.step("share it with another one, then revoke it from both", async () => {
    await toggle(buddyName!)
    expect(await vaultsOfBuddy()).toEqual(["OnePassword"])
    await toggle(["Default_Assistant", buddyName!])
    expect(await vaultsOfBuddy()).toEqual([])
    expect(await vaults(`${id}-2`)).not.toContain("OnePassword")
  })

  await test.step("delete it", async () => {
    await app.open("/console/connectors?tab=Passwords")
    await pick({ screen }, connectionRow({ screen }, id), "Delete")
    await confirm({ screen }, "Delete Vault")
    await expect(connectionRow({ screen }, id)).toBeHidden()
  })

  await test.step("follow the link to the settings without any saved vault", async () => {
    const dialog = screen.getByRole("dialog", "Grant Vault Access")
    await browser.route(/\/connectors\/api\/v1\/passwords(\?|$)/, (route) =>
      route.fulfill({ json: { items: [], total_records: 0 } }))
    await openConsole({ app, browser })
    await pick({ screen }, sandboxRow({ browser }), "Grant Vault Access")
    await expect(dialog).toContainText("No vaults connected yet.")
    await dialog.getByRole("link", "Go to Connectors settings").tap()
    await expect(browser).toHaveURL(/\/connectors\?tab=Passwords/)
  })
})

test("Refuse a wrong Bitwarden key", { tags: ["alone"] }, async ({ app, browser, connections, id, screen }) => {
  const dialog = await startConnection({ app, screen }, "Passwords", "Bitwarden")
  await dialog.getByLabel("Client ID").fill("user.00000000-0000-0000-0000-000000000000")
  await dialog.getByLabel("Client Secret").fill(id)
  await dialog.getByLabel("Master Password").fill(id)
  await browser.locator(".p-password:has(#connector_master_password) .p-password-toggle-mask-icon").tap()
  await expect(dialog.getByLabel("Master Password")).toHaveAttribute("type", "text")
  await dialog.getByRole("button", "Connect").tap()
  await expect(dialog).toBeHidden()
  await connections.nameNewest("passwords", id)
  await toggleConnection(
    { app, browser, screen }, "Grant Vault Access", id, "Default_Assistant",
    { result: "Grant failed. Check the master password and API key." }
  )
  expect((await connections.assigned("passwords")).default).toEqual([])
})

for (const label of ["1Password", "Bitwarden"]) {
  test(`${label} fills a sign-in form`, {
    tags: ["alone"],
    skip: "left out: needs an imitated sign-in page"
  }, async () => {})
}
