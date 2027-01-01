import { expect } from "e2e"
import { apiFor } from "../support/api.ts"
import { needs } from "../support/credentials.ts"
import { domain, token } from "../support/environment.ts"
import { needsNewAccount, test } from "../support/online.ts"
import { answerProviders, approve } from "../support/providers.ts"

for (const provider of ["Google", "GitHub"]) {
  test(`Link a ${provider} account`, {
    tags: ["alone"], timeout: 400_000, ...needs("test_browser.cdp_url"), ...needsNewAccount(),
    ...(provider === "GitHub" && { skip: "left out: needs a spare GitHub account" })
  }, async ({ api, app, browser, screen }) => {
    const enter = async () => {
      await browser.clearCookies()
      await app.open("/u/login")
      await screen.getByRole("button", `Continue with ${provider}`).tap()
      await expect(browser).toHaveURL(/\/console/, { timeout: 90_000 })
      return (await browser.cookies()).find(({ name }) => name === "JWT_Token")!.value
    }
    const link = async () => {
      await browser.clearCookies()
      await browser.setCookies([{ name: "JWT_Token", value: token, domain: `.${domain}`, path: "/", secure: true }])
      await app.open("/console/account")
      await screen.getByRole("button", "More actions").tap()
      await screen.getByRole("menuitem", "Link Account").tap()
      await screen.getByRole("button", `Continue with ${provider}`).tap()
    }
    await answerProviders({ browser }, approve)

    const other = await test.step("create an account with the first sign-in", async () => {
      const other = apiFor(await enter())
      expect((await other("GET", "/auth/session")).newlyCreated).toBe(true)
      return other
    })

    try {
      await test.step("see it refused for a second account", async () => {
        await link()
        await expect(screen.getByText("This account or email is already bound to another user."))
          .toBeVisible({ timeout: 90_000 })
      })
    } finally {
      await other("POST", "/billing/api/v1/delete_account")
    }

    await test.step("link it once the first account is gone", async () => {
      await link()
      await expect(browser).toHaveURL(/\/console\/account/, { timeout: 90_000 })
      const { oauth2 } = await api("GET", "/auth/profile")
      expect(oauth2.map((one: { provider: string }) => one.provider)).toContain(provider.toLowerCase())
    })

    await test.step("sign in to the linked account with it", async () => {
      const { uid } = await api("GET", "/auth/profile")
      expect((await apiFor(await enter())("GET", "/auth/profile")).uid).toBe(uid)
    })
  })
}
