import { expect } from "e2e"
import { account } from "../support/environment.ts"
import { newAddress } from "../support/mail.ts"
import { needsNewAccount, test } from "../support/online.ts"
import { pick, sandboxRow } from "../support/pages/console.ts"
import { signIn } from "../support/pages/login.ts"
import { confirmCancel, openCancelDialog } from "../support/pages/pricing.ts"

test("Delete the account", { tags: ["last"], timeout: 900_000, ...needsNewAccount() }, async ({
  api, app, browser, screen
}) => {
  const { email } = await api("GET", "/auth/profile")
  const [prefix, host] = newAddress("e2e-").split("@")
  if (!email.startsWith(prefix) || !email.endsWith(`@${host}`)) {
    throw new Error(`${email} is not an account that these tests created`)
  }
  const sandboxes = async () =>
    (await api("GET", "/provision/api/v1/provisions?show_deleted=false&limit=100&page=0")).items
  const deleteAccount = async () => {
    await app.open("/console/account")
    await screen.getByRole("button", "More actions").tap()
    await screen.getByRole("menuitem", "Delete Account").tap()
    await screen.getByRole("button", "Confirm Delete").tap()
  }

  await test.step("see it refused while the plan is active", async () => {
    await deleteAccount()
    await expect.soft(screen.getByText("Cannot delete account with an active subscription. Please cancel it first."))
      .toBeVisible()
  })

  if ((await sandboxes()).length > 0) {
    await test.step("delete the sandbox and its backup", async () => {
      const dialog = screen.getByRole("dialog", "Back Up and Delete")
      await app.open("/console/sandbox")
      await pick({ screen }, sandboxRow({ browser }), "Back Up and Delete")
      await dialog.getByLabel("Keep backup").uncheck()
      await dialog.getByRole("button", "Confirm").tap()
      await expect.poll(async () => (await sandboxes()).length, { timeout: 300_000 }).toBe(0)
    })
  }

  await test.step("cancel the trial", async () => {
    await openCancelDialog({ app, browser, screen })
    await confirmCancel({ screen })
  })

  await test.step("delete the account", async () => {
    await expect(async () => {
      await deleteAccount()
      await expect(browser).toHaveURL(/\/u\/login/, { timeout: 15_000 })
    }).toPass({ timeout: 90_000 })
  })

  await test.step("see its password refused", async () => {
    await signIn({ screen }, email, account!.password)
    await expect(screen.getByText(/^Wrong email or password/)).toBeVisible()
  })
})
