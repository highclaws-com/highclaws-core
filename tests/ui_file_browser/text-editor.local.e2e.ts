import { readFile } from "node:fs/promises"
import { expect } from "e2e"
import { entry, fillsWindow, openFolder, typeInEditor } from "../support/pages/files.ts"
import { test } from "../support/test.ts"

test("Edit a text file", async ({ app, browser, files, screen, worktree }) => {
  const path = `/${worktree}/notes.txt`
  const viewer = browser.locator(".viewer-panel")
  const discard = screen.getByRole("button", "Discard changes")
  await files.write(path, "Old line.")

  await test.step("open it and reload it after a change from elsewhere", async () => {
    await openFolder({ app }, worktree)
    await entry({ browser }, "notes.txt").doubleTap()
    await expect(viewer.getByText("Old line.", { exact: false })).toBeVisible()
    await files.write(path, "First line.")
    await viewer.getByRole("button", "Refresh").tap()
    await expect(viewer.getByText("First line.", { exact: false })).toBeVisible()
  })

  await test.step("add text and save it", async () => {
    await typeInEditor({ browser }, " Second line.")
    await browser.keyboard.press("Control+s")
    await expect(viewer.getByText("Saved")).toBeVisible()
    expect(String(await files.read(path))).toBe("First line. Second line.")
  })

  await test.step("download it", async () => {
    const download = await browser.waitForDownload(() => viewer.getByRole("link", "Download").tap())
    expect(String(await readFile(download.absolutePath))).toBe("First line. Second line.")
  })

  await test.step("fill the window with the viewer and shrink it again", async () => {
    await viewer.getByRole("button", "Fullscreen").tap()
    await expect.poll(() => fillsWindow({ browser }, ".viewer-panel")).toBe(true)
    await viewer.getByRole("button", "Windowed").tap()
    await expect.poll(() => fillsWindow({ browser }, ".viewer-panel")).toBe(false)
  })

  await test.step("get a warning before losing a change", async () => {
    await typeInEditor({ browser }, " Lost.")
    await viewer.getByRole("button", "Close").tap()
    await expect(discard).toBeVisible()
    await screen.getByRole("alertdialog").getByRole("button", "Cancel").tap()
    await expect(viewer.getByText("Lost.", { exact: false })).toBeVisible()
    await viewer.getByRole("button", "Close").tap()
    await discard.tap()
    await expect(viewer).toBeHidden()
    expect(String(await files.read(path))).toBe("First line. Second line.")
  })
})
