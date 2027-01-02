import { writeFile } from "node:fs/promises"
import { expect } from "e2e"
import { resetTrial } from "../support/account.ts"
import { domain, newAccount, uid } from "../support/environment.ts"
import { needsSandbox, test } from "../support/online.ts"
import { itemRow, sandboxRow } from "../support/pages/console.ts"

test("Create a sandbox", { tags: ["create-sandbox"], timeout: 1_500_000, ...needsSandbox() }, async ({
  api, app, browser, id, screen
}) => {
  const dialog = screen.getByRole("dialog", "Create Sandbox")
  const options = screen.getByRole("option")
  const units = browser.locator("#create_sandbox_tier")
  const initialModel = browser.locator("#create_sandbox_model")
  if (newAccount) {
    await test.step("reset the trial hours that earlier runs used", () => resetTrial(api))
  } else {
    await test.step(`check the login code for uid ${uid}`, async () => {
      expect(Number((await api("GET", "/auth/profile")).uid)).toBe(uid)
    })
  }
  await app.open("/console/sandbox")
  await screen.getByRole("button", "Create").tap()
  await dialog.getByLabel("Name").fill(id)

  if (newAccount) {
    const { total_vps_units } = await api("GET", "/billing/api/v1/quota/vps")
    const sizes = await api("GET", "/provision/public/tiers")
    if (sizes.at(-1).units > total_vps_units) {
      await test.step("ask for more compute units than the plan has", async () => {
        await units.tap()
        await options.last().tap()
        await dialog.getByRole("button", "Create").tap()
        await expect(dialog).toContainText("Not enough compute units to create this sandbox (View Plans).")
      })
    }
  }

  const { model, node_id } = await test.step("ask for the smallest size, with an included model", async () => {
    await units.tap()
    await options.first().tap()
    await expect(options).toHaveCount(0)
    await initialModel.tap()
    await browser.locator("[role=option]:has(.model-gift-icon)").last().tap()
    const model = (await initialModel.textContent())!
    const [response] = await Promise.all([
      browser.waitForResponse({ method: "POST", url: /\/provision\/api\/v1\/job\// }, { timeout: 30_000 }),
      dialog.getByRole("button", "Create").tap()
    ])
    if (response.status !== 200) throw new Error(await response.text())
    const { provision_id, node_id } = await response.json<{ provision_id: string; node_id: string }>()
    await writeFile(process.env.TEST_SANDBOX_FILE!, provision_id)
    await expect(dialog).toBeHidden({ timeout: 30_000 })
    return { model, node_id }
  })

  const row = sandboxRow({ browser }, `https://${node_id}.${domain}`)
  await test.step("wait until it is ready", () =>
    expect(async () => {
      await screen.getByRole("button", "Refresh").tap()
      await expect(row).toBeVisible({ timeout: 10_000 })
    }).toPass({ timeout: 1_200_000 }))

  await test.step("find its assistant with the chosen model", async () => {
    await row.getByText("Sandbox").tap()
    await itemRow({ browser }, "AI Assistant").getByText("AI Assistant").tap()
    await expect(browser.locator(".agent-card .p-select").first()).toContainText(model)
    await screen.getByRole("dialog", "Configure AI Assistants").getByRole("button", "Close").tap()
  })

  await test.step("open its worktree, which is empty", async () => {
    const tab = await browser.waitForPopup(() => itemRow({ browser }, "folder-1").getByText("Worktree").tap())
    await expect(screen.getByRole("image", "This folder is empty")).toBeVisible({ timeout: 60_000 })
    await tab.close()
  })

  await test.step("open its Home Page", async () => {
    await browser.waitForPopup(() => row.getByRole("link", "Sandbox home page").tap())
    await expect(screen.getByRole("button", "Let's go")).toBeVisible({ timeout: 60_000 })
  })
})
