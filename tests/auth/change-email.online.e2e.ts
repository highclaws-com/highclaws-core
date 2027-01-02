import { writeFile } from "node:fs/promises"
import { expect } from "e2e"
import { account } from "../support/environment.ts"
import { newAddress } from "../support/mail.ts"
import { needsNewAccount, test } from "../support/online.ts"
import { confirmEmail, sendCode } from "../support/pages/login.ts"

test("Change the email address", { tags: ["alone"], timeout: 240_000, ...needsNewAccount() }, async ({
  api, app, browser, id, screen
}) => {
  const email = newAddress(`e2e${id.slice(-4)}`)
  await app.open("/console/account")
  await expect(screen.getByText(account!.email)).toBeVisible()
  await screen.getByRole("button", "More actions").tap()
  await screen.getByRole("menuitem", "Change Email").tap()

  await test.step("send the code to a mistyped address, and correct it", async () => {
    await sendCode({ screen }, newAddress(`typo-${id.slice(2)}`))
    await expect(screen.getByPlaceholder("Email")).toBeDisabled()
    await screen.getByRole("link", "use another email").tap()
  })

  await confirmEmail({ browser, screen }, email)
  await expect(browser).toHaveURL(/\/console\/account/, { timeout: 30_000 })
  await expect(screen.getByText(email)).toBeVisible()
  expect((await api("GET", "/auth/profile")).email).toBe(email)
  await writeFile(process.env.TEST_ACCOUNT_FILE!, JSON.stringify({ ...account, email }))
})
