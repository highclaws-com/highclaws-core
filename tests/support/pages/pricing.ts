import type { WebFixtures } from "@e2e-dev/web"
import { expect, type Locator, type Screen } from "e2e"

type OnBrowser = Pick<WebFixtures, "browser">
type Page = OnBrowser & Pick<WebFixtures, "app"> & { screen: Screen }

async function followToPlans({ browser }: OnBrowser, link: Locator): Promise<void> {
  await Promise.all([browser.waitForResponse("/admission/api/v1/general_availability"), link.tap()])
  await expect(browser).toHaveURL(/\/pricing$/)
}

export async function viewPlans({ app, browser, screen }: Page, units: number, reason: string): Promise<void> {
  const dialog = screen.getByRole("dialog", "Create Sandbox")
  await app.open("/console/sandbox")
  await screen.getByRole("button", "Create").tap()
  await browser.locator("#create_sandbox_tier").tap()
  await screen.getByRole("option", new RegExp(`^${units} \\(`)).tap()
  await dialog.getByRole("button", "Create").tap()
  await expect(dialog).toContainText(reason)
  await followToPlans({ browser }, dialog.getByRole("link", "View Plans"))
}

export async function confirmChange({ browser, screen }: Pick<Page, "browser" | "screen">): Promise<void> {
  await expect(browser).not.toHaveURL(/\/pricing/, { timeout: 30_000 })
  await screen.getByRole("button", "Confirm").tap({ timeout: 60_000 })
  await expect(browser).toHaveURL(/\/pricing/, { timeout: 60_000 })
}

export async function openCancelDialog({ app, browser, screen }: Page, button = "Cancel"): Promise<Locator> {
  await app.open("/console/account")
  await followToPlans({ browser }, screen.getByRole("button", "Change Plan"))
  await screen.getByRole("button", button).tap()
  return screen.getByRole("dialog", "Cancel plan")
}

export async function confirmCancel({ screen }: Pick<Page, "screen">): Promise<void> {
  await screen.getByRole("dialog", "Cancel plan").getByRole("button", "Cancel").tap()
  await expect(screen.getByText("The subscription or purchased plan has been successfully canceled."))
    .toBeVisible({ timeout: 30_000 })
}
