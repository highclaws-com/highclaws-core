import { expect } from "e2e"
import { asAgent } from "../support/containers.ts"
import { openHome, sendFromHome } from "../support/pages/home.ts"
import { expectPicture } from "../support/pages/live-view.ts"
import { test } from "../support/test.ts"

test("Look at a site on an internal port", { tags: ["alone"] }, async ({
  ai, app, browser, id, screen, tabs, worktree
}) => {
  const site = `/worktrees/${worktree}/site`
  const terminal = (command: string, background = false) => ({ tool: "terminal", arguments: { command, background } })
  await ai.script(id, [
    {
      tool: "write_file",
      arguments: { path: `${site}/index.html`, content: `<title>${id}</title><body style="background: green">` }
    },
    terminal(`python3 -m http.server 8077 --directory ${site}`, true),
    terminal("curl -s --retry 10 --retry-connrefused http://localhost:8077"),
    tabs.browse(id, "open http://sandbox_env:8077"),
    { text: "I am checking the layout." }
  ])

  try {
    await test.step("ask the assistant for a site", async () => {
      await openHome({ app, screen })
      await sendFromHome({ screen }, `Build a green website [${id}]`)
      await expect(screen.getByText("I am checking the layout.")).toBeVisible({ timeout: 60_000 })
    })

    await test.step("peek at it in the Browser drawer", async () => {
      await screen.getByRole("button", /Browser/).tap()
      await browser.locator(".tab-title").filter({ hasText: id }).tap()
      await expectPicture({ browser }, "green")
    })
  } finally {
    await tabs.close("sandbox_env:8077")
    await asAgent("sh", "-c", 'pkill -f "[h]ttp.server 8077" || true')
  }
})
