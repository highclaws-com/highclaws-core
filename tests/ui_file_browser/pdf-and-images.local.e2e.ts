import { readFile } from "node:fs/promises"
import { expect } from "e2e"
import { entry, openFolder, pictureWidth } from "../support/pages/files.ts"
import { test } from "../support/test.ts"

const TRACK = "<gpx><trk><name>Coast road</name></trk></gpx>"

test("View a PDF and an image", async ({ app, browser, files, screen, worktree }) => {
  const viewer = browser.locator(".viewer-panel")
  const image = screen.getByRole("image", "picture.png")
  const firstPage = viewer.getByText(/^1 \/ 3$/)
  for (const name of ["pages.pdf", "picture.png"]) {
    await files.write(`/${worktree}/${name}`, await readFile(`fixtures/${name}`))
  }
  await files.write(`/${worktree}/route.gpx`, TRACK)

  await test.step("turn the pages of the PDF", async () => {
    await openFolder({ app }, worktree)
    await entry({ browser }, "pages.pdf").doubleTap()
    await expect(firstPage).toBeVisible()
    await screen.getByRole("button", "Next page").tap()
    await expect(viewer.getByText(/^2 \/ 3$/)).toBeVisible()
    await screen.getByRole("button", "Previous page").tap()
    await expect(firstPage).toBeVisible()
    await screen.getByRole("button", "Two pages").tap()
    await expect(browser.locator(".pdf-page canvas")).toHaveCount(2)
    await screen.getByRole("button", "Single page").tap()
    await expect(browser.locator(".pdf-page canvas")).toHaveCount(1)
  })

  await test.step("go to the image, zoom and drag it", async () => {
    const middle = async () => {
      const { x, y, width, height } = (await image.boundingBox())!
      return { x: x + width / 2, y: y + height / 2 }
    }
    await screen.getByRole("button", "Next file").tap()
    await expect(image).toBeVisible()
    await expect.poll(() => pictureWidth({ browser }, ".viewer-content img")).toBe(120)
    const { width } = (await image.boundingBox())!
    await screen.getByRole("button", "+").tap()
    await expect(viewer.getByText("120%")).toBeVisible()
    await expect.poll(async () => (await image.boundingBox())!.width).toBeGreaterThan(width)
    await screen.getByRole("button", "−").tap()
    await expect(viewer.getByText("100%")).toBeVisible()
    const { x, y } = await middle()
    await browser.mouse.move(x, y)
    await browser.mouse.wheel(0, -500)
    await expect(viewer.getByText("150%")).toBeVisible()
    await screen.swipe({ from: { x, y }, to: { x: x + 100, y } })
    await expect.poll(async () => (await middle()).x).toBeCloseTo(x + 100, 0)
    await screen.getByRole("button", "Reset").tap()
    await expect(viewer.getByText("100%")).toBeVisible()
    await expect.poll(async () => (await middle()).x).toBeCloseTo(x, 0)
  })

  await test.step("step between the files with the arrow keys", async () => {
    await browser.keyboard.press("ArrowLeft")
    await expect(firstPage).toBeVisible()
    await browser.keyboard.press("ArrowRight")
    await expect(image).toBeVisible()
    await browser.keyboard.press("ArrowRight")
    await expect(viewer.getByText("Preview unavailable")).toBeVisible()
  })

  await test.step("download the file that has no preview", async () => {
    const download = await browser.waitForDownload(() => viewer.getByRole("link", "Download file").tap())
    expect(String(await readFile(download.absolutePath))).toBe(TRACK)
  })

  await test.step("go back to the image and close the viewer with Esc", async () => {
    await screen.getByRole("button", "Previous file").tap()
    await expect(image).toBeVisible()
    await browser.keyboard.press("Escape")
    await expect(viewer).toBeHidden()
  })
})
