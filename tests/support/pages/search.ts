import type { WebFixtures } from "@e2e-dev/web"
import { expect, type Screen } from "e2e"

type Page = Pick<WebFixtures, "browser"> & { screen: Screen }

export async function expectResults({ browser, screen }: Page, query: string, paths: string[]): Promise<void> {
  const box = screen.getByPlaceholder("Search local files")
  await expect(async () => {
    await box.blur()
    await box.fill(query)
    await box.press("Enter")
    await expect(browser.locator(".dropdown-item .result-path")).toHaveText(paths, { timeout: 2_000 })
  }).toPass({ timeout: 90_000 })
}
