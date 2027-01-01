import { randomBytes } from "node:crypto"
import { writeFile } from "node:fs/promises"
import { expect } from "e2e"
import { resetTrial } from "../support/account.ts"
import { apiFor } from "../support/api.ts"
import { newAddress } from "../support/mail.ts"
import { needsMailbox } from "../support/online.ts"
import { confirmEmail } from "../support/pages/login.ts"
import { completeFreeCheckout } from "../support/pages/stripe.ts"
import { signedOut as test } from "../support/test.ts"

test("Sign up and start a free trial", { tags: ["sign-up"], timeout: 400_000, ...needsMailbox() }, async ({
  app, browser, id, screen
}) => {
  const email = newAddress(`e2e-${id.slice(2)}`)
  const password = `Aa1!${randomBytes(12).toString("hex")}`

  await test.step(`confirm ${email}`, async () => {
    await app.open("/u/login")
    await screen.getByRole("link", "Signup here").tap()
    await confirmEmail({ browser, screen }, email)
    await expect(browser).toHaveURL(/\/u\/signup\/password/, { timeout: 30_000 })
  })

  const token = await test.step("choose a password", async () => {
    await expect(screen.getByPlaceholder("Email")).toHaveValue(email)
    await screen.getByPlaceholder("Password").fill(password)
    await screen.getByPlaceholder("Confirm Password").fill(password)
    await screen.getByRole("button", "Sign Up").tap()
    await expect(browser).not.toHaveURL(/\/u\/signup/, { timeout: 30_000 })
    const token = (await browser.cookies()).find(({ name }) => name === "JWT_Token")!.value
    await writeFile(process.env.TEST_ACCOUNT_FILE!, JSON.stringify({ email, password, token }))
    return token
  })

  const api = apiFor(token)

  await test.step("start the free trial", async () => {
    await app.open("/pricing")
    await screen.getByRole("button", "Free Trial").tap()
    await screen.getByRole("dialog", "Free Trial").getByRole("button", "Continue").tap()
    await completeFreeCheckout({ browser })
    await expect.poll(async () => (await api("GET", "/billing/api/v1/quota/vps")).total_vps_units, {
      timeout: 60_000
    }).toBeGreaterThan(0)
  })

  await test.step("reset the trial hours that earlier runs used", async () => {
    await resetTrial(api)
    expect((await api("GET", "/billing/api/v1/quota/vps/free-trial-usage")).trial_used_seconds).toBe(0)
  })
})
