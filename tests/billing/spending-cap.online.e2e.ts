import { expect } from "e2e"
import { needsNewAccount, test } from "../support/online.ts"
import { itemRow, openConsole, pick } from "../support/pages/console.ts"
import { openHome, sendFromHome } from "../support/pages/home.ts"

test("Cap the spending of a sandbox", { tags: ["alone"], timeout: 600_000, ...needsNewAccount() }, async ({
  api, app, browser, chats, id, sandbox, screen
}) => {
  const setCap = async (dollars: string) => {
    const dialog = screen.getByRole("dialog", "Sandbox Usage This Period")
    await openConsole({ app, browser }, sandbox.name)
    await pick({ screen }, itemRow({ browser }, "AI Assistant"), "Sandbox Usage")
    await dialog.getByLabel(/^Custom sandbox quota/).fill(dollars)
    await dialog.getByRole("button", "Set").tap()
    await expect(screen.getByText(/^Sandbox quota updated/)).toBeVisible()
  }
  const untilAnswer = (text: string) => expect(async () => {
    await openHome({ app, screen }, sandbox.url)
    await screen.getByRole("button", /New chat/).tap()
    await sendFromHome({ screen }, `[${id}] Reply with only the word ready.`)
    await expect(browser.locator(".msg.agent .md").last()).toContainText(text, { timeout: 45_000 })
  }).toPass({ timeout: 240_000 })

  try {
    await test.step("stop replies with a cap of $0", async () => {
      await setCap("0")
      await untilAnswer("HTTP 4")
    })

    await test.step("get replies again without a cap", async () => {
      await setCap("")
      await untilAnswer("ready")
    })
  } finally {
    await api("POST", `/provision/api/v1/sandbox/model-cap/${sandbox.id}`, { model_cap_dollars: null })
  }
})
