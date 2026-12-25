import { expect } from "e2e"
import { LOCAL_USER } from "../support/account.ts"
import { signIn } from "../support/pages/login.ts"
import { signedOut as test } from "../support/test.ts"

test("Sign in and out", async ({ app, browser, screen }) => {
  await test.step("get the sign-in page instead of the console", async () => {
    await app.open("/console/account")
    await expect(browser).toHaveURL(/\/u\/login\?next=/)
  })

  await test.step("sign in and continue where you were", async () => {
    await signIn({ screen }, LOCAL_USER.email, "wrong password")
    await expect(screen.getByText(/^Wrong email or password/)).toBeVisible()
    await signIn({ screen }, LOCAL_USER.email, LOCAL_USER.password)
    await expect(browser).toHaveURL(/\/console\/account$/)
    await expect(screen.getByText(LOCAL_USER.email)).toBeVisible()
  })

  await test.step("find the picture linked to its editor", async () => {
    const editor = new URLSearchParams({ email: LOCAL_USER.email, scope: "avatars", is_quick_editor: "true" })
    await expect(screen.getByRole("link", "Click to change avatar"))
      .toHaveAttribute("href", `https://gravatar.com/profile?${editor}`)
  })

  await test.step("sign out", async () => {
    await screen.getByRole("button", "Log Out").tap()
    await expect.poll(async () => (await browser.cookies()).map(({ name }) => name)).not.toContain("JWT_Token")
    await app.open("/console/account")
    await expect(browser).toHaveURL(/\/u\/login\?next=/)
  })
})
