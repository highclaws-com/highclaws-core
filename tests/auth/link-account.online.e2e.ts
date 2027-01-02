import type { WebFixtures } from "@e2e-dev/web"
import { expect, type TestFixtures } from "e2e"
import { deleteAccount } from "../support/account.ts"
import { apiFor, type Api } from "../support/api.ts"
import { domain, token } from "../support/environment.ts"
import { needsNewAccount, test } from "../support/online.ts"
import { continueWith, needsProviders } from "../support/providers.ts"

type Page = Pick<WebFixtures, "browser"> & Pick<TestFixtures, "agent" | "app" | "screen">

const PROVIDERS = ["Google", "GitHub"]
const OPTIONS = { tags: ["providers"], timeout: 900_000 }

async function signOut({ browser }: Pick<WebFixtures, "browser">): Promise<void> {
  await browser.clearCookies({ domain: new RegExp(`${domain}$`) })
}

async function enter({ agent, app, browser, screen }: Page, provider: string): Promise<Api> {
  await signOut({ browser })
  await app.open("/u/login")
  await continueWith({ agent, browser, screen }, provider)
  await expect(browser).toHaveURL(new RegExp(`^https://${domain}/console`))
  const { value } = (await browser.cookies()).find(({ name }) => name === "JWT_Token")!
  return apiFor(value)
}

test("Open one account with Google and GitHub of the same email", {
  ...OPTIONS, ...needsProviders(...PROVIDERS), ...needsNewAccount()
}, async ({ agent, app, browser, screen }) => {
  const page = { agent, app, browser, screen }
  const emails: string[] = []

  for (const provider of PROVIDERS) {
    await test.step(`delete the ${provider} account that an earlier run left`, async () => {
      const earlier = await enter(page, provider)
      emails.push((await earlier("GET", "/auth/session")).email)
      await deleteAccount(earlier)
    })
  }
  test.skip(
    emails[0] !== emails[1],
    "needs test_browser.google_account as the primary email of test_browser.github_account"
  )

  const google = await enter(page, "Google")
  const github = await enter(page, "GitHub")
  expect((await github("GET", "/auth/profile")).uid).toBe((await google("GET", "/auth/profile")).uid)
  await deleteAccount(google)
})

for (const provider of PROVIDERS) {
  test(`Link a ${provider} account`, {
    ...OPTIONS, ...needsProviders(provider), ...needsNewAccount()
  }, async ({ agent, api, app, browser, screen }) => {
    const page = { agent, app, browser, screen }
    const link = async () => {
      await signOut({ browser })
      await browser.setCookies([{ name: "JWT_Token", value: token, domain: `.${domain}`, path: "/", secure: true }])
      await app.open("/console/account")
      await screen.getByRole("button", "More actions").tap()
      await screen.getByRole("menuitem", "Link Account").tap()
      const [{ url }] = await Promise.all([
        browser.waitForRequest(/\/console\/account$|oauth2failure=/, { timeout: 150_000 }),
        continueWith(page, provider)
      ])
      return url
    }
    const timesLinked = async () => (await api("GET", "/auth/profile")).oauth2
      .filter((one: { provider: string }) => one.provider === provider.toLowerCase()).length

    await test.step("delete the account that an earlier run left", async () => {
      await deleteAccount(await enter(page, provider))
    })

    const other = await test.step("create an account with the first sign-in", async () => {
      const other = await enter(page, provider)
      expect((await other("GET", "/auth/session")).newlyCreated).toBe(true)
      return other
    })

    await test.step("see it refused for a second account", async () => {
      expect(await link()).toContain("oauth2failure=account_already_bound_to_others")
      expect(await timesLinked()).toBe(0)
      await deleteAccount(other)
    })

    await test.step("link it to the second account, where doing so again changes nothing", async () => {
      for (let time = 0; time < 2; time++) {
        expect(await link()).not.toContain("oauth2failure")
        expect(await timesLinked()).toBe(1)
      }
    })

    await test.step("sign in to the linked account with it", async () => {
      const { uid } = await api("GET", "/auth/profile")
      const linked = await enter(page, provider)
      expect((await linked("GET", "/auth/profile")).uid).toBe(uid)
    })
  })
}
