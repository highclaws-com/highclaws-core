import type { WebFixtures } from "@e2e-dev/web"
import { expect, type TestFixtures } from "e2e"
import { needsAgent } from "./agent.ts"
import { needsSignedInChromium } from "./browser.ts"
import { credential, needs } from "./credentials.ts"
import { domain } from "./environment.ts"

type Page = Pick<WebFixtures, "browser"> & Pick<TestFixtures, "agent" | "screen">

function accountOf(provider: string): string {
  return `test_browser.${provider.toLowerCase()}_account`
}

export function needsProviders(...providers: string[]): { skip?: string } {
  return { ...needsSignedInChromium(), ...needsAgent(), ...needs(...providers.map(accountOf)) }
}

export async function continueWith({ agent, browser, screen }: Page, provider: string): Promise<void> {
  await screen.getByRole("button", `Continue with ${provider}`).tap()
  await agent.act(
    "Continue to {site} with the {provider} account {account}, and authorize {site} if asked." +
    " Finish once a page of {site} is open." +
    " Never type a password or a code. If one is asked for, report a failure.",
    { params: { site: domain, provider, account: credential(accountOf(provider)) } }
  )
  await expect(browser).toHaveURL(new RegExp(`^https://${domain}/`))
}

export async function cancelSignIn({ browser }: Pick<WebFixtures, "browser">): Promise<void> {
  await browser.route(/\/auth\/oauth2\/\w+\?/, async (route) => {
    const { status, headers } = await route.fetch()
    const { searchParams } = new URL(headers.location!)
    const location = `${searchParams.get("redirect_uri")}?error=access_denied&state=${searchParams.get("state")}`
    await route.fulfill({ status, headers: { ...headers, location } })
  })
}
