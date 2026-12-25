import type { WebFixtures } from "@e2e-dev/web"
import { expect, type Screen } from "e2e"
import { verificationCode } from "../mail.ts"

type OnScreen = { screen: Screen }

export async function signIn({ screen }: OnScreen, email: string, password: string): Promise<void> {
  await screen.getByPlaceholder("Email").fill(email)
  await screen.getByPlaceholder("Password").fill(password)
  await screen.getByRole("button", "Login").tap()
}

export async function sendCode({ screen }: OnScreen, address: string): Promise<void> {
  await screen.getByPlaceholder("Email").fill(address)
  await screen.getByRole("button", "Send Code").tap()
  await expect(screen.getByText("Code sent successfully to your email.")).toBeVisible({ timeout: 60_000 })
}

export async function confirmEmail(
  { browser, screen }: Pick<WebFixtures, "browser"> & OnScreen, address: string
): Promise<void> {
  await sendCode({ screen }, address)
  const code = await verificationCode(address)
  await browser.locator(".p-inputotp-input").first().tap()
  await browser.keyboard.type(code)
}
