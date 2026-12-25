import { expect } from "e2e"
import { test } from "../support/test.ts"

test("Follow Get Started to the end", { tags: ["alone"] }, async ({ ai, app, browser, connections, screen }) => {
  await test.step("see the plan, the sandbox and its model", async () => {
    await app.open("/console")
    await expect(browser).toHaveURL(/\/console\/get-started$/)
    await expect(screen.getByText("Sandbox created")).toBeVisible({ timeout: 30_000 })
    await expect(screen.getByText(new RegExp(`^${ai.connection} connected to `))).toBeVisible()
    await expect(screen.getByRole("button", "Next")).toBeDisabled()
  })

  await test.step("try the model", async () => {
    await screen.getByRole("button", "Send greeting").tap()
    await expect(browser.locator("blockquote")).toHaveText("OK", { timeout: 30_000 })
    await screen.getByRole("button", "Next").tap()
  })

  await test.step("skip the messaging app and open the sandbox list", async () => {
    await screen.getByRole("button", "Skip for now").tap()
    await screen.getByRole("link", "Go to sandbox").tap()
    await expect(browser).toHaveURL(/\/console\/sandbox$/)
  })

  await test.step("land on the sandbox list from now on", async () => {
    await app.open("/console")
    await expect(browser).toHaveURL(/\/console\/sandbox$/)
  })
})
