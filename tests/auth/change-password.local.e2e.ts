import { expect } from "e2e"
import { LOCAL_USER } from "../support/account.ts"
import { signIn } from "../support/pages/login.ts"
import { test } from "../support/test.ts"

test("Change the password", { tags: ["alone"] }, async ({ api, app, browser, id, screen }) => {
  const password = `New-Password-${id}`
  const enter = async (first: string, second: string) => {
    await screen.getByPlaceholder("Password").fill(first)
    await screen.getByPlaceholder("Confirm Password").fill(second)
  }

  try {
    await test.step("find it blocked without an email address", async () => {
      await browser.route("/auth/profile", (route) => route.fulfill({ json: { email: null } }))
      await app.open("/u/change/password")
      await expect(screen.getByText("No email bound to this account. You cannot set a password yet.")).toBeVisible()
      await enter(password, password)
      await expect(screen.getByRole("button", "Change Password")).toBeDisabled()
      await browser.unroute("/auth/profile")
    })

    await test.step("choose a new one", async () => {
      await app.open("/console/account")
      await screen.getByRole("button", "More actions").tap()
      await screen.getByRole("menuitem", "Change Password").tap()
      await enter("new-password", "new-password")
      await expect(screen.getByText("Password must contain at least one uppercase letter.")).toBeVisible()
      await enter(password, `${password}!`)
      await expect(screen.getByText("Passwords do not match.")).toBeVisible()
      await enter(password, password)
      await browser.locator(".p-password-unmask-icon").first().tap()
      await expect(screen.getByPlaceholder("Password")).toHaveAttribute("type", "text")
      await screen.getByRole("button", "Change Password").tap()
      await expect(browser).toHaveURL(/\/console\/account$/)
    })

    await test.step("sign in with it", async () => {
      await screen.getByRole("button", "Log Out").tap()
      await signIn({ screen }, LOCAL_USER.email, LOCAL_USER.password)
      await expect(screen.getByText(/^Wrong email or password/)).toBeVisible()
      await signIn({ screen }, LOCAL_USER.email, password)
      await expect(browser).toHaveURL(/\/console\//)
    })
  } finally {
    await api("POST", "/auth/bind", { method: "password", password: LOCAL_USER.password })
  }
})
