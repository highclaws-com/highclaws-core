import type { WebFixtures } from "@e2e-dev/web"
import { expect, type Locator, type Screen } from "e2e"

type Page = Pick<WebFixtures, "app" | "browser"> & { screen: Screen }

export async function keptBackup({ app, browser, screen }: Page, sandbox: string): Promise<Locator> {
  await app.open("/console/sandbox")
  await screen.getByRole("switch").tap()
  await browser.locator(`tr[aria-level='1']:has-text("${sandbox}") .p-treetable-node-toggle-button`).first().tap()
  return browser.locator("tr[aria-level='2']").filter({ hasText: "File Backup" })
}

export async function takeSnapshot(dialog: Locator): Promise<string> {
  const newest = dialog.getByRole("link", /\.zip$/).first()
  const name = async () => await newest.isVisible() ? (await newest.textContent())!.trim() : ""
  await expect(dialog.getByText("Loading")).toBeHidden()
  const before = await name()
  await dialog.getByRole("button", "New Backup").tap()
  await expect.poll(async () => ["", before].includes(await name()), { timeout: 180_000 }).toBe(false)
  return await name()
}

export async function backUpFiles(dialog: Locator): Promise<void> {
  await dialog.getByRole("button", "New Backup").tap()
  await expect(dialog.getByText(/^started /)).toBeVisible()
  await expect(dialog.getByText(/^finished (a few seconds|a minute) ago/)).toBeVisible({ timeout: 180_000 })
}
