import { expect } from "e2e"
import { connectionRow } from "../support/pages/connections.ts"
import { test } from "../support/test.ts"

const PAGES = { Connect: "connectors", Account: "account", Guide: "get-started", Sandbox: "sandbox" }
const TABS = {
  "AI Models": "Connect AI Model",
  "Password Vaults": "Connect Password Vault",
  "Messaging Apps": "Create Connector"
}

test("Move between the pages of the console", async ({ ai, app, browser, screen }) => {
  await app.open("/console/sandbox")
  for (const [name, path] of Object.entries(PAGES)) {
    await test.step(`open ${name}`, async () => {
      await browser.locator("button:has(.pi-bars)").tap()
      await screen.getByRole("menuitem", name).tap()
      await expect(browser).toHaveURL(new RegExp(`/console/${path}`))
      await expect(screen.getByRole("menuitem", name)).toBeHidden()
    })
  }

  await test.step("switch between the tabs of Connect", async () => {
    await app.open("/console/connectors")
    for (const [tab, title] of Object.entries(TABS)) {
      const dialog = screen.getByRole("dialog", title)
      await screen.getByRole("button", tab).tap()
      await expect(connectionRow({ screen }, ai.connection)).toBeVisible({ visible: tab === "AI Models" })
      await screen.getByRole("button", "Connect").tap()
      await dialog.getByRole("button", "Cancel").tap()
      await expect(dialog).toBeHidden()
    }
  })
})
