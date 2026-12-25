import { expect } from "e2e"
import { nodeId } from "../support/environment.ts"
import { openConsole, pick, sandboxRow } from "../support/pages/console.ts"
import { test } from "../support/test.ts"

test("Check CPU, memory and storage", async ({ app, browser, files, screen, worktree }) => {
  const dialog = screen.getByRole("dialog", "Resource monitor")
  await files.write(`/${worktree}/movie.mov`, Buffer.alloc(3 * 1024 * 1024))
  await openConsole({ app, browser })

  await test.step("see on its row how much a worktree uses", () =>
    expect(async () => {
      await screen.getByRole("button", "Refresh").tap()
      await browser.locator(`tr:has-text("${worktree}") .disk-meter`).hover()
      await expect(screen.getByRole("tooltip")).toContainText("This worktree: 3 MiB", { timeout: 1_000 })
    }).toPass({ timeout: 60_000 }))

  await pick({ screen }, sandboxRow({ browser }), "Resource monitor")

  for (const range of ["1 hour", "24 hours", "3 days", "10 min"]) {
    await test.step(`see the last ${range}`, async () => {
      await dialog.getByRole("button", range).tap()
      await expect(browser.locator("[role=dialog] canvas")).toBeVisible({ timeout: 30_000 })
      await expect(dialog).toContainText(/CPU:?\s*\d+ vCPU/)
      await expect(dialog).toContainText(/RAM:?\s*[\d.]+ GiB/)
    })
  }

  await test.step("refresh it until a newer sample arrives", async () => {
    const refresh = async () => {
      const [response] = await Promise.all([
        browser.waitForResponse(/\/sandbox\/usage\//),
        browser.locator("[role=dialog] button:has(.pi-refresh)").tap()
      ])
      const { cpu_percent } = await response.json<{ cpu_percent: { timestamp: number }[] }>()
      return cpu_percent.at(-1)!.timestamp
    }
    const before = await refresh()
    await expect.poll(refresh).toBeGreaterThan(before)
  })

  await test.step("read a sample under the pointer", async () => {
    await browser.locator("[role=dialog] .u-over").hover()
    await expect(dialog).toContainText(/CPU:?\s*[\d.]+%/)
    await expect(dialog).toContainText(/RAM:?\s*[\d.]+% \([\d.]+ GiB\)/)
  })

  await test.step("copy the sandbox's ID", async () => {
    await dialog.getByRole("button", nodeId).tap()
    expect(await browser.evaluate(() => navigator.clipboard.readText())).toBe(nodeId)
  })
})

test("Read the exact time of a sample", async ({ app, browser, screen }) => {
  await openConsole({ app, browser })
  await pick({ screen }, sandboxRow({ browser }), "Resource monitor")
  await browser.locator("[role=dialog] .u-over").hover()
  await expect(screen.getByRole("dialog", "Resource monitor").getByText(/\d{1,2}:\d{2}/)).toBeVisible()
})
