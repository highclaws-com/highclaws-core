import { expect } from "e2e"
import { ownSandbox } from "../support/assistants.ts"
import { itemRow, openConsole, pick } from "../support/pages/console.ts"
import { test } from "../support/test.ts"

const USAGE = {
  used_microdollars: 3_930_000,
  used_quota__model_tokens: {
    "maker/model": {
      input_tokens: 1_200_000, output_tokens: 18_500, cache_read_tokens: 620_000, cache_write_tokens: 31_000
    }
  },
  pricing: { "maker/model": { input_price: 2.5, output_price: 10, cache_read_price: 0.25, cache_write_price: 3 } }
}

test("Set a quota for a sandbox", async ({ api, app, browser, screen }) => {
  const { provision_id, model_cap_dollars }: Record<string, unknown> = await ownSandbox(api)
  const dialog = screen.getByRole("dialog", "Sandbox Usage This Period")
  await browser.route(`/billing/api/v1/usage/sandbox/${provision_id}`, (route) => route.fulfill({ json: USAGE }))

  try {
    await test.step("compare it with the spending of this period", async () => {
      await openConsole({ app, browser })
      await pick({ screen }, itemRow({ browser }, "AI Assistant"), "Sandbox Usage")
      await dialog.getByLabel(/^Custom sandbox quota/).fill("20")
      await dialog.getByRole("button", "Set").tap()
      await expect(dialog).toContainText("$3.93 of $20.00 used")
    })

    await test.step("open it again with the gauge icon", async () => {
      await openConsole({ app, browser })
      await browser.locator("tr:has-text('AI Assistant') .pi-gauge").tap()
      await expect(dialog).toContainText("$3.93 of $20.00 used")
    })
  } finally {
    await api("POST", `/provision/api/v1/sandbox/model-cap/${provision_id}`, { model_cap_dollars })
  }
})

test("Check the usage of the account", async ({ app, browser, screen }) => {
  const models = browser.locator(".model-quota-panel")
  let quota_microdollars = 10_000_000
  await browser.route("/billing/api/v1/quota/free-model", (route) =>
    route.fulfill({ json: { ...USAGE, quota_microdollars } }))
  await browser.route("/billing/api/v1/quota/storage", (route) =>
    route.fulfill({ json: { used_s3_cents: 42, total_quota_s3_cents: 100 } }))
  await browser.route("/connectors/public/model-context", (route) =>
    route.fulfill({ json: { maker: { model: 128_000 } } }))

  await test.step("see how much of each quota is used", async () => {
    await app.open("/console/account")
    await expect(browser.locator(".usage-panel").filter({ hasText: "Backup usage" })).toContainText("42%")
    await expect(models).toContainText("$3.93 of $10.00 used")
  })

  await test.step("refresh after more credits arrived", async () => {
    quota_microdollars = 15_000_000
    await screen.getByRole("button", "Refresh").tap()
    await expect(models).toContainText("$3.93 of $15.00 used")
  })

  await test.step("see the tokens, the context and the prices of a model", async () => {
    await models.getByRole("button", "Details").tap()
    for (const detail of [
      "Input tokens (1.2M)", "Output tokens (18.5K)", "Cache read (620K)", "Cache write (31K)",
      "$2.5 in · $10 out · $0.25 cache · $3 write /1M"
    ]) {
      await expect(models).toContainText(detail)
    }
    await expect(browser.locator(".model-quota-panel .usage-caption:has(.pi-book)")).toHaveText("128K")
  })
})
