import { chromium } from "playwright-core"
import { credential } from "./credentials.ts"

const browser = await chromium.connectOverCDP(credential("test_browser.cdp_url"))
for (const url of ["https://accounts.google.com", "https://github.com/login"]) {
  await (await browser.contexts()[0]!.newPage()).goto(url)
}
await browser.close()
