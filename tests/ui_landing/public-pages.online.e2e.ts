import { expect } from "e2e"
import { send } from "../support/api.ts"
import { siteUrl } from "../support/environment.ts"
import { signedOut as test } from "../support/test.ts"

const LANGUAGES = {
  "en-US": {
    features: "Features",
    pricing: "Pricing",
    legal: ["Open Source Notice", "Terms of Service", "Privacy Policy"],
    missing: "Page Not Found"
  },
  "de-DE": {
    features: "Funktionen",
    pricing: "Preise",
    legal: ["Open-Source-Hinweis", "Nutzungsbedingungen", "Datenschutzerklärung"],
    missing: "Seite nicht gefunden"
  }
}

for (const [language, { features, pricing, legal, missing }] of Object.entries(LANGUAGES)) {
  test(`Read the public pages in ${language}`, async ({ app, browser, screen }) => {
    const pageErrors = () => browser.evaluate(() => (window as unknown as { pageErrors: string[] }).pageErrors)
    await browser.addInitScript(() => {
      const errors: string[] = []
      Object.assign(window, { pageErrors: errors })
      window.addEventListener("error", ({ message }) => errors.push(message))
      window.addEventListener("unhandledrejection", ({ reason }) => errors.push(String(reason)))
    }, null)

    await test.step("landing page", async () => {
      await app.open(`/?lang=${language}`)
      await expect(screen.getByRole("link", features).first()).toBeVisible()
      expect(await pageErrors()).toEqual([])
    })

    await test.step("legal pages", async () => {
      for (const name of legal) {
        const link = await screen.getByRole("link", name).getAttribute("href")
        expect((await send("GET", new URL(link!, siteUrl).href)).status, `${name}: ${link}`).toBe(200)
      }
    })

    await test.step("pricing page", async () => {
      await app.open(`/pricing?lang=${language}`)
      await expect(screen.getByRole("heading", pricing)).toBeVisible()
      await expect(browser.locator("#pricing .p-card").filter({ hasText: "$" })).toHaveCount(4)
      expect(await pageErrors()).toEqual([])
    })

    await test.step("a page that does not exist", async () => {
      await app.open(`/no-such-page?lang=${language}`)
      await expect.poll(() => browser.title()).toBe(missing)
    })
  })
}
