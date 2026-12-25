import { expect } from "e2e"
import { needsAccount, test } from "../support/online.ts"
import { itemRow, openConsole, pick, sandboxRow } from "../support/pages/console.ts"
import { expectRealAnswers } from "../support/pages/conversation.ts"

test("Use an included model", { tags: ["alone"], timeout: 600_000, ...needsAccount() }, async ({
  api, app, assistants, browser, chats, files, sandbox, screen, worktree
}) => {
  const used = async () => (await api("GET", "/billing/api/v1/quota/free-model")).used_microdollars
  const before = await used()

  await test.step("pick a model with a gift icon", async () => {
    await openConsole({ app, browser }, sandbox.name)
    await pick({ screen }, sandboxRow({ browser }, sandbox.name), "Configure AI Assistants")
    await browser.locator(".agent-card .p-select").first().tap()
    await browser.locator("[role=option]:has(.model-gift-icon)").first().tap()
    await screen.getByRole("dialog", "Configure AI Assistants").getByRole("button", "Confirm").tap()
    await expect(screen.getByText("AI assistants configured successfully.")).toBeVisible({ timeout: 90_000 })
  })

  await expectRealAnswers({ app, browser, screen }, { files, url: sandbox.url, worktree })

  await test.step("find its usage in Sandbox Usage", async () => {
    const dialog = screen.getByRole("dialog", "Sandbox Usage This Period")
    await expect.poll(used, { timeout: 180_000 }).toBeGreaterThan(before)
    await openConsole({ app, browser }, sandbox.name)
    await pick({ screen }, itemRow({ browser }, "AI Assistant"), "Sandbox Usage")
    await dialog.getByRole("button", "Details").tap()
    await expect(dialog).toContainText(/Input tokens.*Output tokens/)
  })

  await test.step("find it on the account page", async () => {
    await app.open("/console/account")
    await browser.locator(".model-quota-panel .details-button").tap()
    await expect(browser.locator(".model-quota-panel .model-detail").first())
      .toContainText(/Input tokens.*Output tokens/)
  })
})
