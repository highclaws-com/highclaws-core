import { expect } from "e2e"
import { ownSandbox } from "../support/assistants.ts"
import { itemRow, sandboxRow } from "../support/pages/console.ts"
import { test } from "../support/test.ts"

test("Rename and sort sandboxes", async ({ api, app, browser, id, screen }) => {
  const { provision_id, name: before } = await ownSandbox(api)
  const names = browser.locator("tr[aria-level='1'] .editable-name")
  const dates = browser.locator("tr[aria-level='1'] td:nth-child(2)")
  const sandbox = sandboxRow({ browser })

  try {
    await test.step("rename the sandbox with the Enter key, then by clicking elsewhere", async () => {
      const field = browser.locator(".editable-input")
      await app.open("/console/sandbox")
      for (const name of [`${id}-2`, id]) {
        await names.first().tap()
        await field.fill(name)
        await (name === id ? browser.locator("th").getByText("Status").tap() : field.press("Enter"))
        await expect.poll(async () => (await ownSandbox(api)).name).toBe(name)
        await browser.reload()
        await expect(names.first()).toHaveText(name)
      }
    })

    await test.step("expand and collapse its row with its label", async () => {
      const content = itemRow({ browser }, "AI Assistant")
      await sandbox.getByText("Sandbox").tap()
      await expect(content).toBeVisible()
      await sandbox.getByText("Sandbox").tap()
      await expect(content).toBeHidden()
    })

    await test.step("see exact dates", async () => {
      await expect(sandbox).toContainText(/ ago/)
      await browser.locator("th:has-text('Created') button").tap()
      await expect(sandbox).not.toContainText(/ ago/)
      await expect(sandbox).toContainText(/\d{1,2}:\d{2}/)
    })

    await test.step("include deleted sandboxes", async () => {
      const { items } = await api("GET", "/provision/api/v1/provisions?show_deleted=true&limit=10")
      await screen.getByRole("switch").tap()
      await expect(names).toHaveText(items.map(({ name }: { name: string }) => name))
    })

    await test.step("sort them in both directions", async () => {
      const { compare } = new Intl.Collator("en", { ignorePunctuation: true, sensitivity: "base" })
      const shown = {
        Instance: () => names.filter({ hasText: /^[\w-]+$/ }).allTextContents(),
        Created: async () => (await dates.allTextContents()).map((date) => new Date(date).toISOString())
      }
      const sort = async (column: keyof typeof shown, direction: 1 | -1) => {
        await browser.locator("th").getByText(column).tap()
        await expect(async () => {
          const values = await shown[column]()
          expect(values).toEqual(values.toSorted((a, b) => direction * compare(a, b)))
        }).toPass({ timeout: 15_000 })
      }
      await sort("Instance", 1)
      await sort("Instance", -1)
      await sort("Created", -1)
      await sort("Created", 1)
    })
  } finally {
    await api("POST", `/provision/api/v1/sandbox/rename/${provision_id}/${before}`)
  }
})
