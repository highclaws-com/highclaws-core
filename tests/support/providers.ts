import type { WebFixtures } from "@e2e-dev/web"
import { chromium } from "playwright-core"
import { credential } from "./credentials.ts"

export async function approve(address: string): Promise<string> {
  const url = new URL(address)
  url.searchParams.set("login_hint", credential("new_account.gmail_address"))
  url.searchParams.set("hl", "en")

  const yours = await chromium.connectOverCDP(credential("test_browser.cdp_url"))
  const page = await yours.contexts()[0]!.newPage()
  try {
    const agree = page.getByRole("button", { name: "Continue", exact: true })
      .or(page.locator("button[name=authorize][value='1']"))
    const session = await page.context().newCDPSession(page)
    const callback = new Promise<string>((resolve) => {
      session.on("Fetch.requestPaused", ({ request }) => resolve(request.url))
    })
    await session.send("Fetch.enable", { patterns: [{ urlPattern: "*/auth/oauth2/*/callback?*" }] })
    page.goto(url.href).catch(() => {})
    const agreed = agree.click({ noWaitAfter: true, timeout: 60_000 }).then(() => callback)
    return await Promise.race([callback, agreed])
  } finally {
    await page.close()
    await yours.close()
  }
}

export async function cancel(address: string): Promise<string> {
  const { searchParams } = new URL(address)
  return `${searchParams.get("redirect_uri")}?error=access_denied&state=${searchParams.get("state")}`
}

export async function answerProviders(
  { browser }: Pick<WebFixtures, "browser">, answer: (address: string) => Promise<string>
): Promise<void> {
  await browser.route(/\/auth\/oauth2\/\w+\?/, async (route) => {
    const { status, headers } = await route.fetch()
    await route.fulfill({ status, headers: { ...headers, location: await answer(headers.location!) } })
  })
}
