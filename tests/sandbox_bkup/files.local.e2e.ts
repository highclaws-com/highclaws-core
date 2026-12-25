import { expect } from "e2e"
import { backUpFiles } from "../support/pages/backups.ts"
import { itemRow, openConsole, pick } from "../support/pages/console.ts"
import { entry } from "../support/pages/files.ts"
import { test } from "../support/test.ts"

test("Back up all worktrees", { timeout: 300_000 }, async ({ app, browser, files, screen, worktree }) => {
  const dialog = screen.getByRole("dialog", "Back Up Files")
  await files.write(`/${worktree}/recipe.md`, "Tomato soup")

  await test.step("start a backup", async () => {
    await openConsole({ app, browser })
    await pick({ screen }, itemRow({ browser }, worktree), "Back Up Files")
    await backUpFiles(dialog)
  })

  await test.step("find the file in the backup", async () => {
    await browser.waitForPopup(() => dialog.getByRole("link", "View backed-up worktrees").tap())
    await entry({ browser }, worktree).doubleTap()
    await expect(entry({ browser }, "recipe.md")).toBeVisible()
  })
})
