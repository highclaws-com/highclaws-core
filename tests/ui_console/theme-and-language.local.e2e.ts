import { expect } from "e2e"
import german from "../../app/ui_console/src/locales/de-DE/translation.json" with { type: "json" }
import { test } from "../support/test.ts"

test("Switch the theme and the language", async ({ app, browser, screen }) => {
  const root = browser.locator("html")

  await test.step("switch to the dark theme and to German", async () => {
    await app.open("/console/sandbox")
    await browser.locator("button:has(.pi-moon)").tap()
    await browser.locator("button:has(.pi-language)").tap()
    await screen.getByRole("menuitem", "Deutsch").tap()
    await expect(browser).toHaveClass(root, /\bp-dark\b/)
    await expect(screen.getByRole("button", german.refresh)).toBeVisible()
  })

  await test.step("find both kept after a reload", async () => {
    await browser.reload()
    await expect(browser).toHaveClass(root, /\bp-dark\b/)
    await expect(screen.getByRole("button", german.refresh)).toBeVisible()
  })

  await test.step("find both passed on to the Home Page", async () => {
    await expect(screen.getByRole("link", german.sandbox_homepage))
      .toHaveAttribute("href", /lang=de-DE&theme=dark/)
  })
})
