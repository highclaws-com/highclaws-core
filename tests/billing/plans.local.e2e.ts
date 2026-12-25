import { describe, expect } from "e2e"
import { createInviteCode } from "../support/account.ts"
import { confirmCancel, confirmChange, openCancelDialog, viewPlans } from "../support/pages/pricing.ts"
import { completeFreeCheckout, payWithTestCard } from "../support/pages/stripe.ts"
import { signedIn as test } from "../support/test.ts"

describe("Plans", { serial: true, tags: ["billing"], timeout: 300_000 }, () => {
  test("Start a free trial without and with an invite code", async ({ api, app, browser, screen }) => {
    const code = await createInviteCode()
    const plan = browser.locator(".summary-tile").first()
    const dialog = screen.getByRole("dialog", "Free Trial")
    const hasCode = dialog.getByLabel("I have an invite code")
    const enterCode = async () => {
      await screen.getByRole("button", "Free Trial").tap()
      await hasCode.check()
      await dialog.getByRole("textbox").first().tap()
      await browser.keyboard.type(code)
      await expect(dialog).toContainText("Invite code validated.")
    }
    const start = async (hours: number) => {
      await dialog.getByRole("button", "Continue").tap()
      await completeFreeCheckout({ browser })
      await expect(async () => {
        await app.open("/console/account")
        await expect(browser.locator(".usage-panel").filter({ hasText: "Free trial hours" }))
          .toContainText(`total ${hours} hours`, { timeout: 5_000 })
      }).toPass({ timeout: 60_000 })
    }

    await test.step("wait until a server has room for a sandbox", () =>
      expect.poll(async () => (await api("GET", "/admission/api/v1/general_availability")).general_avail, {
        timeout: 90_000
      }).toBeGreaterThan(0))

    await test.step("get to the plans from a sandbox that needs one", () =>
      viewPlans({ app, browser, screen }, 1, "You have not subscribed to any plan"))

    await test.step("enter a code, but start without it", async () => {
      await enterCode()
      await hasCode.uncheck()
      await start(4)
    })

    await test.step("go back instead of canceling", async () => {
      const cancelDialog = await openCancelDialog({ app, browser, screen })
      await expect(cancelDialog.getByLabel("Cancel immediately")).toBeChecked()
      await expect(cancelDialog.getByLabel("Cancel immediately")).toBeDisabled()
      await cancelDialog.getByRole("button", "Go Back").tap()
      await expect(cancelDialog).toBeHidden()
      await app.open("/console/account")
      await expect(plan).toContainText(/Free Trial.*Active/)
    })

    await test.step("cancel", async () => {
      await openCancelDialog({ app, browser, screen })
      await confirmCancel({ screen })
      await app.open("/console/account")
      await expect(plan).toContainText(/Canceled|Inactive/)
    })

    await test.step("start again with the code", async () => {
      await app.open("/pricing")
      await enterCode()
      await start(6)
    })
  })

  test("Buy a plan with two compute units", async ({ api, app, browser, screen }) => {
    const plan = browser.locator(".summary-tile").first()

    await test.step("leave the yearly plan unpaid", async () => {
      const dialog = screen.getByRole("dialog", "Yearly")
      await app.open("/pricing")
      await screen.getByRole("button", "Subscribe Yearly").tap()
      await dialog.getByRole("button", "Go Back").tap()
      await expect(dialog).toBeHidden()
      await screen.getByRole("button", "Subscribe Yearly").tap()
      await dialog.getByRole("button", "Continue").tap()
      await expect(browser.locator("[data-testid='hosted-payment-submit-button']")).toBeVisible({ timeout: 60_000 })
      await app.open("/console/account")
      await expect(plan).toContainText(/Free Trial.*Active/)
    })

    await test.step("pay for the monthly plan", async () => {
      const dialog = screen.getByRole("dialog", "Standard")
      await app.open("/pricing")
      await screen.getByRole("button", "Subscribe Now").first().tap()
      await browser.locator("#quantity").tap()
      await screen.getByRole("option", "2").tap()
      await expect(dialog).toContainText(/\d+ vCPU, \d+ GiB memory, \d+ GiB worktrees/)
      await dialog.getByRole("button", "Continue").tap()
      await payWithTestCard({ browser })
      await expect.poll(async () => (await api("GET", "/billing/api/v1/quota/vps")).total_vps_units, {
        timeout: 60_000
      }).toBe(2)
      await app.open("/console/account")
      await expect(plan).toContainText(/Standard.*Active/)
      await expect(browser.locator(".vps-panel")).toContainText("0 / 2")
    })

    await test.step("find the credits of the invite code gone with the trial", async () => {
      const { pricing, quota_microdollars } = await api("GET", "/billing/api/v1/quota/free-model")
      const { standard, _: others } = pricing.quota_per_plan_quantity
      expect(quota_microdollars).toBe(2 * (standard ?? others))
    })
  })

  test("Change the compute units", async ({ api, app, browser, screen }) => {
    await viewPlans({ app, browser, screen }, 3, "Not enough compute units to create this sandbox")
    await browser.locator("span:has(> button:disabled)").first().hover()
    await expect(screen.getByRole("tooltip"))
      .toHaveText("Fully cancel your current plan before choosing this option.")
    await screen.getByRole("link", "Change quantity").tap()
    await browser.locator("#quantity").tap()
    await screen.getByRole("option", "3").tap()
    await screen.getByRole("dialog", "Standard").getByRole("button", "Continue").tap()
    await confirmChange({ browser, screen })
    await expect.poll(async () => (await api("GET", "/billing/api/v1/quota/vps")).total_vps_units, {
      timeout: 60_000
    }).toBe(3)
  })

  test("Switch to the yearly plan", async ({ api, app, browser, screen }) => {
    await app.open("/pricing")
    await screen.getByRole("button", "Subscribe Yearly").tap()
    await screen.getByRole("dialog", "Yearly").getByRole("button", "Continue").tap()
    await confirmChange({ browser, screen })
    await expect.poll(async () => (await api("GET", "/billing/api/v1/subscription")).plan.name, {
      timeout: 60_000
    }).toBe("yearly")
    await app.open("/console/account")
    await expect(browser.locator(".summary-tile").first()).toContainText(/Yearly.*Active/)
    await expect(browser.locator(".vps-panel")).toContainText("0 / 3")
  })

  test("Add model credits", async ({ api, app, browser, screen }) => {
    const quota = async () => (await api("GET", "/billing/api/v1/quota/free-model")).quota_microdollars
    const dialog = screen.getByRole("dialog", "Add Model Credits")
    const amount = dialog.getByLabel("Amount (USD)")
    const credits = async () => Number((await dialog.textContent())!.match(/You get\s*\$(\d+)/)![1])
    const before = await quota()

    await app.open("/console/account")
    await screen.getByRole("button", "Add Model Credits").tap()
    const offered = await credits()
    await amount.fill("25")
    await amount.press("Tab")
    await expect(dialog).toContainText(/You pay\s*\$25/)
    const bought = await credits()
    expect(bought).toBeGreaterThan(offered)
    await dialog.getByRole("button", "Checkout").tap()
    await payWithTestCard({ browser })
    await expect(screen.getByText(/^Payment received\./)).toBeVisible()
    await expect.poll(quota, { timeout: 60_000 }).toBe(before + bought * 1_000_000)
    await screen.getByRole("button", "Refresh").tap()
    await expect(browser.locator(".model-quota-panel")).toContainText(`of $${before / 1_000_000 + bought}.00 used`)
  })

  test("Read invoices and set Auto-Cancel", async ({ api, app, browser, screen }) => {
    await test.step("open the newest invoice", async () => {
      await app.open("/console/account")
      const invoice = browser.locator(".invoice-section tbody tr").first()
      await expect(invoice).toContainText("Settled")
      for (const icon of ["external-link", "file-pdf"]) {
        const link = await browser.locator(`.invoice-section a:has(.pi-${icon})`).first().getAttribute("href")
        expect((await fetch(link!)).status, link!).toBe(200)
      }
    })

    await test.step("read which period without activity counts", async () => {
      const { month_start, month_end } = (await api("GET", "/billing/api/v1/subscription")).current_usage
      const day = (time: string) => new Date(time).toLocaleDateString("en-US", { dateStyle: "long" })
      await browser.locator("label[for=auto_cancel_cb] .pi-question-circle").hover()
      await expect(screen.getByRole("tooltip"))
        .toHaveText(`Current billing cycle: ${day(month_start)} to ${day(month_end)}`)
    })

    await test.step("switch Auto-Cancel", async () => {
      const autoCancel = browser.locator("#auto_cancel_cb")
      const before = await autoCancel.isChecked()
      await (before ? autoCancel.uncheck() : autoCancel.check())
      await expect(screen.getByText("Auto-cancel preference updated.")).toBeVisible()
      await browser.reload()
      await expect.poll(() => autoCancel.isChecked()).toBe(!before)
    })
  })

  test("Cancel, resume and end a plan", async ({ api, app, browser, screen }) => {
    const plan = browser.locator(".summary-tile").first()

    await test.step("cancel at the end of the period", async () => {
      await openCancelDialog({ app, browser, screen })
      await confirmCancel({ screen })
      await app.open("/console/account")
      await expect(plan).toContainText("Not renewing")
    })

    await test.step("see the account kept until then", async () => {
      const dialog = screen.getByRole("dialog", "Delete Account")
      const askToDelete = async () => {
        await screen.getByRole("button", "More actions").tap()
        await screen.getByRole("menuitem", "Delete Account").tap()
      }
      await askToDelete()
      await dialog.getByRole("button", "Cancel").tap()
      await expect(dialog).toBeHidden()
      await askToDelete()
      await dialog.getByRole("button", "Confirm Delete").tap()
      await expect(screen.getByText("Cannot delete account with an active subscription. Please cancel it first."))
        .toBeVisible()
    })

    await test.step("close the reminder of the last days for this session", async () => {
      const end = new Date(Date.now() + 3 * 24 * 60 * 60 * 1_000)
      const reminder = screen.getByRole("alert").filter({ hasText: "will not renew automatically" })
      const answer = await api("GET", "/billing/api/v1/subscription")
      answer.subscription.cycle_end = end.toISOString()
      await browser.route("/billing/api/v1/subscription", (route) => route.fulfill({ json: answer }))
      await app.open("/console/sandbox")
      await expect(reminder).toContainText(`Your plan ends on ${end.toLocaleDateString("en-US")}`)
      await reminder.getByRole("button", "Close").tap()
      await browser.reload()
      const tab = await browser.newTab()
      await app.open("/console/sandbox")
      await expect(reminder).toBeVisible()
      await tab.close()
      await expect(reminder).toBeHidden()
      await browser.unroute("/billing/api/v1/subscription")
    })

    await test.step("resume", async () => {
      await app.open("/pricing")
      await screen.getByRole("button", "Resume").tap()
      await screen.getByRole("dialog", "Yearly").getByRole("button", "Continue").tap()
      await expect(screen.getByText("Your plan has been updated.")).toBeVisible()
      await app.open("/console/account")
      await expect(plan).toContainText("Active")
    })

    await test.step("cancel immediately, now that a new plan has replaced it", async () => {
      const { plans } = await api("GET", "/billing/public/plans")
      const yearly = plans.find(({ name }: { name: string }) => name === "yearly")
      plans.push({ ...yearly, id: 0 })
      yearly.price_internal_key = null
      await browser.route("/billing/public/plans", (route) => route.fulfill({ json: { plans } }))
      const dialog = await openCancelDialog({ app, browser, screen }, "Cancel Old Plan")
      await dialog.getByLabel("Cancel immediately").check()
      await expect(dialog).toContainText("we will return the remaining value as balance for your next subscription")
      await confirmCancel({ screen })
      await app.open("/console/account")
      await expect(plan).toContainText(/Canceled|Inactive/)
    })
  })

  test("Go back to the free trial", async ({ app, browser, screen }) => {
    const dialog = screen.getByRole("dialog", "Free Trial")
    await app.open("/pricing")
    await screen.getByRole("button", "Free Trial").tap()
    await dialog.getByRole("button", "Continue").tap()
    await expect(dialog).toBeHidden({ timeout: 30_000 })
    await completeFreeCheckout({ browser })
    await app.open("/console/account")
    await expect(browser.locator(".summary-tile").first()).toContainText(/Free Trial.*Active/)
  })
})
