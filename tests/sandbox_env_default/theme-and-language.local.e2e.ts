import { expect } from "e2e"
import { openHome } from "../support/pages/home.ts"
import { test } from "../support/test.ts"

test("Switch the theme and the language of the Home Page", async ({ app, browser, screen }) => {
  const root = browser.locator("html")

  await test.step("pick another theme and German", async () => {
    await openHome({ app, screen })
    await screen.getByRole("combobox").first().selectOption("Candy")
    await screen.getByRole("combobox").last().selectOption("Deutsch")
    await expect(root).toHaveAttribute("data-theme", "candy")
    await expect(screen.getByRole("button", /Neuer Chat/)).toBeVisible()
  })

  await test.step("find both kept after a reload", async () => {
    await browser.reload()
    await expect(root).toHaveAttribute("data-theme", "candy")
    await expect(screen.getByRole("button", /Neuer Chat/)).toBeVisible()
  })
})
