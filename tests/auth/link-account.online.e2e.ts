import { expect, secrets } from "e2e"
import { credential, needs } from "../support/credentials.ts"
import { account } from "../support/environment.ts"
import { oneTimeCode } from "../support/one-time-code.ts"
import { needsNewAccount, test } from "../support/online.ts"

test("Link a GitHub account", {
  tags: ["alone"],
  timeout: 240_000,
  ...needs("github.username", "github.password", "github.totp_secret"),
  ...needsNewAccount(),
  skip: "left out: signs in on GitHub's page"
}, async ({ api, app, browser, screen }) => {
  await test.step("sign in to GitHub", async () => {
    await app.open("/console/account")
    await screen.getByRole("button", "More actions").tap()
    await screen.getByRole("menuitem", "Link Account").tap()
    await screen.getByRole("button", "Continue with GitHub").tap()
    await screen.getByLabel("Username or email address").fill(credential("github.username"))
    await screen.getByLabel("Password").fill(secrets.get("github.password"))
    await browser.locator("input[name=commit]").tap()
    await browser.locator("#app_totp").fill(oneTimeCode(credential("github.totp_secret")))
  })

  await test.step("approve and come back", async () => {
    const approve = browser.locator("button[name=authorize][value='1']")
    await expect(async () => {
      if (await approve.isVisible()) await approve.tap()
      await expect(browser).toHaveURL(/\/console\/account/, { timeout: 5_000 })
    }).toPass({ timeout: 60_000 })
    const { oauth2 } = await api("GET", "/auth/profile")
    expect(oauth2.map(({ provider }: { provider: string }) => provider)).toContain("github")
  })

  await test.step("log out and sign in to the same account with GitHub", async () => {
    await screen.getByRole("button", "Log Out").tap()
    await expect(browser).toHaveURL(/\/u\/login/)
    await screen.getByRole("button", "Continue with GitHub").tap()
    await expect(browser).toHaveURL(/\/console/, { timeout: 60_000 })
    await app.open("/console/account")
    await expect(screen.getByText(account!.email)).toBeVisible()
  })
})
