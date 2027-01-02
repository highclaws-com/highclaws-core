import { expect } from "e2e"
import { apiFor } from "../support/api.ts"
import { needs } from "../support/credentials.ts"
import { domain, token } from "../support/environment.ts"
import { needsNewAccount, test } from "../support/online.ts"
import { answerProviders, approve } from "../support/providers.ts"

for (const provider of ["Google", "GitHub"]) {
  test(`Link a ${provider} account`, {
    tags: ["alone"],
    timeout: 600_000,
    ...needs("test_browser.cdp_url", `test_browser.${provider.toLowerCase()}_account`),
    ...needsNewAccount()
  }, async ({ api, app, browser, screen }) => {
    const proceed = screen.getByRole("button", `Continue with ${provider}`)
    const enter = async () => {
      await browser.clearCookies()
      await app.open("/u/login")
      await proceed.tap()
      await expect(browser).toHaveURL(/\/console/, { timeout: 90_000 })
      return (await browser.cookies()).find(({ name }) => name === "JWT_Token")!.value
    }
    const link = async () => {
      await browser.clearCookies()
      await browser.setCookies([{ name: "JWT_Token", value: token, domain: `.${domain}`, path: "/", secure: true }])
      await app.open("/console/account")
      await screen.getByRole("button", "More actions").tap()
      await screen.getByRole("menuitem", "Link Account").tap()
      const [{ url }] = await Promise.all([
        browser.waitForRequest(/\/console\/account$|oauth2failure=/, { timeout: 90_000 }),
        proceed.tap()
      ])
      return url
    }
    const timesLinked = async () => (await api("GET", "/auth/profile")).oauth2
      .filter((one: { provider: string }) => one.provider === provider.toLowerCase()).length

    await answerProviders({ browser }, approve)

    const other = await test.step("create an account with the first sign-in", async () => {
      const other = apiFor(await enter())
      expect((await other("GET", "/auth/session")).newlyCreated).toBe(true)
      return other
    })

    try {
      await test.step("see it refused for a second account", async () => {
        expect(await link()).toContain("oauth2failure=account_already_bound_to_others")
        expect(await timesLinked()).toBe(0)
      })
    } finally {
      await test.step("delete the first account", async () => {
        expect((await other("POST", "/billing/api/v1/delete_account")).pass).toBe(true)
      })
    }

    await test.step("link it to the second account, where doing so again changes nothing", async () => {
      for (let time = 0; time < 2; time++) {
        expect(await link()).not.toContain("oauth2failure")
        expect(await timesLinked()).toBe(1)
      }
    })

    await test.step("sign in to the linked account with it", async () => {
      const { uid } = await api("GET", "/auth/profile")
      expect((await apiFor(await enter())("GET", "/auth/profile")).uid).toBe(uid)
    })
  })
}
