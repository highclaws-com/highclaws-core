import { readFile } from "node:fs/promises"
import { expect } from "e2e"
import { entry, fillsWindow, openFolder } from "../support/pages/files.ts"
import { test } from "../support/test.ts"

const SUBTITLES = ["ass", "vtt", "srt"]

test("Play audio and video", async ({ app, browser, files, screen, worktree }) => {
  const time = (selector: string) =>
    browser.evaluate((query: string) => document.querySelector<HTMLMediaElement>(query)?.currentTime ?? 0, selector)
  const viewer = browser.locator(".viewer-panel")
  const player = browser.locator(".art-video-player")
  const subtitle = browser.locator(".art-subtitle")
  const playVideo = browser.locator(".art-control-playAndPause")
  const playSound = browser.locator(".viewer-content button.w-14")
  await files.write(`/${worktree}/tone.mp3`, await readFile("fixtures/tone.mp3"))
  for (const format of SUBTITLES) {
    await files.write(`/${worktree}/${format}.mp4`, await readFile("fixtures/clip.mp4"))
    await files.write(`/${worktree}/${format}.${format}`, await readFile(`fixtures/clip.${format}`))
  }

  for (const format of SUBTITLES) {
    await test.step(`play a video with its .${format} subtitles`, async () => {
      await openFolder({ app }, worktree)
      await entry({ browser }, `${format}.mp4`).doubleTap()
      await expect.poll(() => time("video")).toBeGreaterThan(0.5)
      await expect(subtitle).toContainText("Hello from the subtitle file")
    })
  }

  await test.step("save the current frame as a picture", async () => {
    await player.hover()
    const frame = await browser.waitForDownload(() => browser.locator(".art-control-screenshot").tap())
    expect((await readFile(frame.absolutePath)).subarray(1, 4).toString()).toBe("PNG")
  })

  await test.step("play it slower and shift its subtitles", async () => {
    const setting = (name: string) => browser.locator(".art-setting-item").filter({ hasText: name })
    const offset = browser.locator(".art-setting-range")
    await browser.locator(".art-control-setting").tap()
    await setting("Play Speed").tap()
    await setting("0.5").tap()
    await expect.poll(() => browser.evaluate(() => document.querySelector("video")!.playbackRate)).toBe(0.5)
    await offset.fill("10")
    await expect(subtitle).not.toContainText("Hello from the subtitle file")
    await offset.fill("0")
    await expect(subtitle).toContainText("Hello from the subtitle file")
    await browser.locator(".art-control-setting").tap()
  })

  await test.step("fill the window, then the whole screen", async () => {
    const wholeWindow = browser.locator(".art-control-fullscreenWeb")
    const wholeScreen = browser.locator(".art-control-fullscreen")
    const onWholeScreen = () => browser.evaluate(() => document.fullscreenElement !== null)
    await wholeWindow.tap()
    await expect.poll(() => fillsWindow({ browser }, ".art-video-player")).toBe(true)
    await wholeWindow.tap()
    await expect.poll(() => fillsWindow({ browser }, ".art-video-player")).toBe(false)
    await wholeScreen.tap()
    await expect.poll(onWholeScreen).toBe(true)
    await wholeScreen.tap()
    await expect.poll(onWholeScreen).toBe(false)
  })

  await test.step("skip from both sides and start again at the end", async () => {
    const { x, y, width, height } = (await player.boundingBox())!
    const skip = (side: number) => screen.doubleTapAt({ x: x + width * side, y: y + height / 2 })
    await expect.poll(() => time("video")).toBeGreaterThan(1)
    await skip(0.9)
    await expect.poll(() => time("video")).toBeLessThan(1)
    await playVideo.tap()
    await skip(0.9)
    await expect.poll(() => time("video")).toBeGreaterThan(5)
    await skip(0.1)
    await expect.poll(() => time("video")).toBe(0)
  })

  await test.step("keep watching in a floating window", async () => {
    await playVideo.tap()
    await browser.locator(".art-control-pip").tap()
    await expect.poll(() => browser.evaluate(() => document.pictureInPictureElement !== null)).toBe(true)
    await viewer.getByRole("button", "Close").tap()
    await expect(viewer).toBeHidden()
    const before = await time("video")
    await expect.poll(() => time("video")).not.toBe(before)
    expect(await browser.evaluate(() => document.pictureInPictureElement !== null)).toBe(true)
  })

  await test.step("play a sound, pause it and skip forward and back", async () => {
    await entry({ browser }, "tone.mp3").doubleTap()
    await playSound.tap()
    await expect.poll(() => time("audio")).toBeGreaterThan(0.5)
    await playSound.tap()
    await expect.poll(() => browser.evaluate(() => document.querySelector("audio")!.paused)).toBe(true)
    expect(await time("audio")).toBeLessThan(7)
    await screen.getByRole("button", "Forward 30 seconds").tap()
    await expect.poll(() => time("audio")).toBeGreaterThan(7)
    await screen.getByRole("button", "Back 15 seconds").tap()
    await expect.poll(() => time("audio")).toBe(0)
  })

  await test.step("drag its timeline", async () => {
    const { x, y, width, height } = (await browser.locator(".viewer-content input").first().boundingBox())!
    const handle = { x: x + height / 2, y: y + height / 2 }
    await screen.swipe({ from: handle, to: { ...handle, x: x + width / 2 } })
    await expect.poll(() => time("audio")).toBeCloseTo(4, 0)
  })
})
