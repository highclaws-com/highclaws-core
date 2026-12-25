import type { WebFixtures } from "@e2e-dev/web"
import { expect, type Locator, type Screen } from "e2e"

type Page = Pick<WebFixtures, "app"> & { screen: Screen }

export async function startConnection(
  { app, screen }: Page, tab: "Models" | "Connectors" | "Passwords", provider: string
): Promise<Locator> {
  await app.open(`/console/connectors?tab=${tab}`)
  await screen.getByRole("button", "Connect").tap()
  await screen.getByRole("combobox", "Provider").tap()
  await screen.getByRole("option", new RegExp(`^${provider.replace(/[()]/g, "\\$&")}`)).tap()
  return screen.getByRole("dialog")
}

export function connectionRow({ screen }: Pick<Page, "screen">, text: string): Locator {
  return screen.getByRole("row").filter({ hasText: text })
}

export async function renameConnection(
  { browser, screen }: Pick<WebFixtures, "browser"> & Pick<Page, "screen">, name: string, newName: string
): Promise<void> {
  const field = browser.locator(".editable-input")
  await browser.locator(".editable-name").filter({ hasText: name }).first().tap()
  await field.fill(newName)
  await field.press("Enter")
  await browser.reload()
  await expect(connectionRow({ screen }, newName)).toBeVisible()
}
