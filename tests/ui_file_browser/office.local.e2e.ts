import { readFile } from "node:fs/promises"
import { expect } from "e2e"
import { inSandbox } from "../support/containers.ts"
import { entry, openFolder } from "../support/pages/files.ts"
import { test } from "../support/test.ts"

const SAMPLES = "../app/ui_console/tutorial/en-US/002-Files-and-Worktrees/sample-files"

test("Edit an office document", async ({ app, browser, files, worktree }) => {
  const editor = browser.frameLocator("iframe[name=office_frame]")
  await files.write(`/${worktree}/notes.docx`, await readFile("fixtures/notes.docx"))

  await test.step("open the document in the office editor", async () => {
    await openFolder({ app }, worktree)
    await entry({ browser }, "notes.docx").doubleTap()
    await expect(editor.frameLocator(".iframe-welcome-modal").getByRole("heading").first())
      .toBeVisible({ timeout: 60_000 })
    await browser.keyboard.press("Escape")
    await expect(editor.locator("#modal-dialog-onboarding-tour")).toBeVisible()
    await browser.keyboard.press("Escape")
    await expect(editor.locator(".iframe-welcome-modal, .jsdialog-overlay")).toHaveCount(0)
  })

  await test.step("type into it and save", async () => {
    await editor.locator("#document-canvas").tap()
    await browser.keyboard.press("Control+End")
    await browser.keyboard.type(" Budget approved.")
    await browser.keyboard.press("Control+s")
    await expect.poll(() =>
      inSandbox("sandbox_env", "unzip", "-p", `/worktrees/${worktree}/notes.docx`, "word/document.xml"))
      .toContain("Meeting notes. Budget approved.")
  })

  await test.step("open the slides and the sheet of the tutorial", async () => {
    const contents = {
      "sample-presentation.pptx": editor.locator("#slide-sorter [role=option]").nth(3),
      "sample-budget.xlsx": editor.getByRole("tab", "Home budget")
    }
    for (const [name, content] of Object.entries(contents)) {
      await files.write(`/${worktree}/${name}`, await readFile(`${SAMPLES}/${name}`))
      await openFolder({ app }, worktree)
      await entry({ browser }, name).doubleTap()
      await expect(content).toBeVisible({ timeout: 60_000 })
    }
  })
})
