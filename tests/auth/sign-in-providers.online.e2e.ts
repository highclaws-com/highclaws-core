import { expect } from "e2e"
import { signedOut as test } from "../support/test.ts"

const PROVIDERS = {
  Google: /^https:\/\/accounts\.google\.com\//,
  GitHub: /^https:\/\/github\.com\/login/
}

for (const [provider, page] of Object.entries(PROVIDERS)) {
  test(`Open the sign-in page of ${provider}`, async ({ app, browser, screen }) => {
    await app.open("/u/login")
    await screen.getByRole("button", `Continue with ${provider}`).tap()
    await expect(browser).toHaveURL(page, { timeout: 30_000 })
    await expect(browser).not.toHaveURL(/error/)
  })
}
