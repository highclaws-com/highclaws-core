import { expect } from "e2e"
import { answerProviders, cancel } from "../support/providers.ts"
import { signedOut as test } from "../support/test.ts"

const PAGES = {
  Google: /^https:\/\/accounts\.google\.com\//,
  GitHub: /^https:\/\/github\.com\/login/
}

for (const [provider, page] of Object.entries(PAGES)) {
  test(`Open the sign-in page of ${provider}`, async ({ app, browser, screen }) => {
    await app.open("/u/login")
    await screen.getByRole("button", `Continue with ${provider}`).tap()
    await expect(browser).toHaveURL(page, { timeout: 30_000 })
    await expect(browser).not.toHaveURL(/error/)
  })

  test(`Cancel signing in with ${provider}`, async ({ app, browser, screen }) => {
    await answerProviders({ browser }, cancel)
    await app.open("/u/login?next=%2Fconsole%2Faccount")
    await screen.getByRole("button", `Continue with ${provider}`).tap()
    await expect(browser).toHaveURL(/next=%2Fconsole%2Faccount&oauth2failure=provider/, { timeout: 30_000 })
  })
}
