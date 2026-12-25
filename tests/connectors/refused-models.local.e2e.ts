import { expect } from "e2e"
import { startConnection } from "../support/pages/connections.ts"
import { test } from "../support/test.ts"

test("Refuse a wrong API key", async ({ app, screen }) => {
  await test.step("see the provider's own error", async () => {
    const dialog = await startConnection({ app, screen }, "Models", "OpenRouter")
    await dialog.getByLabel("API Token").fill("sk-or-wrong")
    await dialog.getByLabel("Default Model ID").fill("openai/gpt-4o-mini")
    await dialog.getByRole("button", "Test Connection").tap()
    await expect(dialog).toContainText("Connection test failed: HTTP 401")
  })
})

test("Refuse a Codex or Grok sign-in that is not approved", async ({ app, screen }) => {
  await test.step("continue without approving the Grok code", async () => {
    const dialog = await startConnection({ app, screen }, "Models", "xAI Grok (OAuth)")
    await expect(dialog.getByRole("link", /Open the sign-in page/))
      .toHaveAttribute("href", /^https:\/\/accounts\.x\.ai\//)
    await expect(dialog).toContainText(/Approve sign-in code [A-Z0-9]{4}-?[A-Z0-9]{4} on the opened page/)
    await dialog.getByRole("button", "Continue").tap()
    await expect(dialog).toContainText("Sign-in is not approved yet")
  })

  await test.step("continue with a made-up Codex address", async () => {
    const dialog = await startConnection({ app, screen }, "Models", "OpenAI Codex (OAuth)")
    await expect(dialog.getByRole("link", /Open the sign-in page/))
      .toHaveAttribute("href", /^https:\/\/auth\.openai\.com\//)
    await dialog.getByLabel("Callback URL").fill("http://localhost:1455/auth/callback?code=made-up&state=made-up")
    await dialog.getByRole("button", "Continue").tap()
    await expect(dialog).toContainText("Sign-in failed")
  })
})
