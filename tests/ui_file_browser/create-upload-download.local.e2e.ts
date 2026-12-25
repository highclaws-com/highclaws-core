import { readFile } from "node:fs/promises"
import { expect } from "e2e"
import { inSandbox } from "../support/containers.ts"
import { itemRow, openConsole, pick } from "../support/pages/console.ts"
import { createEntry, entry, select, tool } from "../support/pages/files.ts"
import { test } from "../support/test.ts"

test("Create, upload and download files", async ({ app, browser, files, screen, worktree }) => {
  const picture = await readFile("fixtures/picture.png")
  const path = browser.locator(".path-breadcrumb")
  const goUp = screen.getByRole("button", "Go up")
  const uploads = browser.locator(".upload-widget")

  await test.step("open the worktree from its menu and its icon in the console", async () => {
    const row = itemRow({ browser }, worktree)
    await openConsole({ app, browser })
    const tab = await browser.waitForPopup(() => pick({ screen }, row, "Open"))
    await expect(path).toContainText(worktree)
    await tab.close()
    await browser.waitForPopup(() => row.getByText("Worktree").tap())
    await expect(path).toContainText(worktree)
  })

  await test.step("create a folder and a text file", async () => {
    await createEntry({ browser, screen }, "photos")
    await expect(entry({ browser }, "photos")).toBeVisible()
    await createEntry({ browser, screen }, "notes.txt", "Text file")
    await expect(entry({ browser }, "notes.txt")).toBeVisible()
  })

  await test.step("open the empty folder and go up again", async () => {
    await entry({ browser }, "photos").doubleTap()
    await goUp.tap()
    await expect(entry({ browser }, "notes.txt")).toBeVisible()
  })

  await test.step("upload a picture into the folder", async () => {
    await entry({ browser }, "photos").doubleTap()
    await expect(goUp).toBeVisible()
    await browser.locator("input[type=file]").setInputFiles("fixtures/picture.png")
    await expect(entry({ browser }, "picture.png")).toBeVisible()
    expect(picture.equals(await files.read(`/${worktree}/photos/picture.png`))).toBe(true)
    await expect(uploads).toContainText("Recent uploads (1/1)")
    await uploads.getByRole("button", "Close").tap()
    await expect(uploads).toBeHidden()
  })

  await test.step("drop two more files, one of them too large", async () => {
    const limit = Number(await inSandbox("file_api", "printenv", "MAX_UPLOAD_MB"))
    await browser.evaluate((size: number) => {
      const list = document.querySelector(".file-browser-view")!
      const dataTransfer = new DataTransfer()
      dataTransfer.items.add(new File([new Uint8Array(size)], "movie.mov"))
      dataTransfer.items.add(new File(["Lisbon"], "dropped.txt"))
      list.dispatchEvent(new DragEvent("drop", { dataTransfer, bubbles: true }))
      return null
    }, limit * 1024 * 1024 + 1)
    await expect(entry({ browser }, "dropped.txt")).toBeVisible()
    expect(String(await files.read(`/${worktree}/photos/dropped.txt`))).toBe("Lisbon")
    await expect(uploads).toContainText("Recent uploads (2/3)")
    await expect(uploads).toContainText("movie.mov is larger than")
    expect(await files.names(`/${worktree}/photos`)).toEqual(["dropped.txt", "picture.png"])
    await uploads.getByRole("button", "Clear").tap()
    await expect(uploads).toBeHidden()
  })

  await test.step("sort by name and by size", async () => {
    const names = browser.locator(".name-cell").filter({ hasNotText: ".." })
    await browser.locator("th").getByText("Name").tap()
    await expect(names).toHaveText(["picture.png", "dropped.txt"])
    await browser.locator("th").getByText("Size").tap()
    await expect(names).toHaveText(["dropped.txt", "picture.png"])
  })

  await test.step("see the exact time of a change", async () => {
    const row = screen.getByRole("row").filter({ hasText: "picture.png" })
    await expect(row).toContainText(/ ago$/)
    await browser.locator("th button").tap()
    await expect(row).toContainText(/\d{1,2}:\d{2}:\d{2}/)
  })

  await test.step("refresh to see a file from elsewhere", async () => {
    await files.write(`/${worktree}/photos/elsewhere.txt`, "Porto")
    await screen.getByRole("button", "Refresh").tap()
    await expect(entry({ browser }, "elsewhere.txt")).toBeVisible()
  })

  await test.step("copy the paths of a file and of its folder", async () => {
    const copy = browser.locator(".path-toolbar-start button:has(.pi-clipboard)")
    const copied = () => browser.evaluate(() => navigator.clipboard.readText())
    await select({ browser }, "picture.png")
    await copy.tap()
    await expect.poll(copied).toBe(`/worktrees/${worktree}/photos/picture.png`)
    await screen.tapAt({ x: "50%", y: "95%" })
    await expect(path).not.toContainText("picture.png")
    await copy.tap()
    await expect.poll(copied).toMatch(new RegExp(`^/worktrees/${worktree}/photos/?$`))
  })

  await test.step("download the picture again", async () => {
    await select({ browser }, "picture.png")
    const download = await browser.waitForDownload(() => tool({ browser }, "download").tap())
    expect(picture.equals(await readFile(download.absolutePath))).toBe(true)
  })
})
