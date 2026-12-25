import { expect } from "e2e"
import { sandboxUrl } from "../support/environment.ts"
import { confirm, openConsole, pick, sandboxRow } from "../support/pages/console.ts"
import { test } from "../support/test.ts"

test("Close and start the shared browser", { tags: ["alone"], timeout: 240_000 }, async ({
  api, app, browser, screen, tabs
}) => {
  const running = async () => (await api("GET", `${sandboxUrl}/mgr/api/v1/overview`)).browser.status === "ok"

  try {
    await test.step("close it", async () => {
      await openConsole({ app, browser })
      await pick({ screen }, sandboxRow({ browser }), "Close Browser")
      await confirm({ screen }, "Close Browser")
      await expect(screen.getByText("The browser is closed.")).toBeVisible()
      expect(await running()).toBe(false)
    })

    await test.step("start it", async () => {
      await browser.reload()
      await pick({ screen }, sandboxRow({ browser }), "Start Browser")
      await expect(screen.getByText("The browser has started.")).toBeVisible({ timeout: 90_000 })
      expect(await running()).toBe(true)
    })
  } finally {
    if (!await running()) await api("PUT", `${sandboxUrl}/mgr/api/v1/browser`)
    await tabs.ready()
  }
})
