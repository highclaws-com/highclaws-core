import type { WebFixtures } from "@e2e-dev/web"
import { expect } from "e2e"

type OnBrowser = Pick<WebFixtures, "browser">

const SUBMIT = "[data-testid='hosted-payment-submit-button']"

export async function completeFreeCheckout({ browser }: OnBrowser): Promise<void> {
  const submit = browser.locator(SUBMIT)
  await expect(async () => {
    if (await submit.isVisible()) await submit.tap()
    await expect(browser).toHaveURL(/\/console/, { timeout: 5_000 })
  }).toPass({ timeout: 90_000 })
}

export async function payWithTestCard({ browser }: OnBrowser): Promise<void> {
  const cardOption = browser.locator("[data-testid='card-accordion-item-button']")
  const country = browser.locator("#billingCountry")
  const postalCode = browser.locator("#billingPostalCode")
  const saveForLater = browser.locator("#enableStripePass")

  await expect(browser.locator(SUBMIT)).toBeVisible({ timeout: 60_000 })
  if (await cardOption.isVisible()) await cardOption.tap()
  await browser.locator("#cardNumber").fill("4242424242424242")
  await browser.locator("#cardExpiry").fill("1240")
  await browser.locator("#cardCvc").fill("123")
  await browser.locator("#billingName").fill("Test User")
  if (await country.isVisible()) {
    await country.selectOption({ value: "US" })
    await postalCode.fill("10001")
  }
  if (await saveForLater.isVisible() && await saveForLater.isChecked()) await saveForLater.uncheck()
  await browser.locator(SUBMIT).tap()
  await expect(browser).toHaveURL(/\/console/, { timeout: 90_000 })
}
