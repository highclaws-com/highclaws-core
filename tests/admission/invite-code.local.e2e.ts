import { expect } from "e2e"
import { createInviteCode } from "../support/account.ts"
import { test } from "../support/test.ts"

test("Redeem an invite code", async ({ api, app, browser, screen }) => {
  const code = await createInviteCode()
  const dialog = screen.getByRole("dialog", "Use Invite Code")
  const enterCode = async () => {
    await app.open("/console/account")
    await screen.getByRole("button", "Use Invite Code").tap()
    await browser.locator("[role=dialog] input").first().tap()
    await browser.keyboard.type(code)
  }
  const quota = async () => (await api("GET", "/billing/api/v1/quota/free-model")).quota_microdollars
  const before = await quota()

  await test.step("redeem it", async () => {
    await enterCode()
    await expect(dialog).toContainText("Code accepted.")
    await dialog.getByRole("button", "Redeem").tap()
    await expect(screen.getByText("Invite code successfully redeemed.")).toBeVisible()
  })

  await test.step("get a full trial with more hours and credits", async () => {
    await expect(browser.locator(".usage-panel").filter({ hasText: "Free trial hours" })).toContainText("total 6 hours")
    expect((await api("GET", "/billing/api/v1/quota/vps/free-trial-usage")).trial_used_seconds).toBeLessThan(120)
    expect(await quota()).toBe(before + 3_000_000)
  })

  await test.step("see it refused the second time", async () => {
    await enterCode()
    await expect(dialog).toContainText("Invalid code. Please check and try again.")
    await expect(dialog.getByRole("button", "Redeem")).toBeDisabled()
  })
})
