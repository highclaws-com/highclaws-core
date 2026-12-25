import type { WebFixtures } from "@e2e-dev/web"
import { expect, type Screen } from "e2e"

type OnBrowser = Pick<WebFixtures, "browser">

const VIEW = "iframe[src*=web-browser-webrtc]"

export async function expectPicture(
  { browser }: OnBrowser, color: "red" | "green" | "blue", { framed = true }: { framed?: boolean } = {}
): Promise<void> {
  await expect.poll(() => browser.evaluate((view: string | null) => {
    const page = view ? document.querySelector<HTMLIFrameElement>(view)?.contentDocument : document
    const video = page?.querySelector("video")
    if (!video?.videoWidth) return "no picture"
    const canvas = document.createElement("canvas")
    const context = canvas.getContext("2d")!
    context.drawImage(video, video.videoWidth / 2, video.videoHeight * 0.8, 1, 1, 0, 0, 1, 1)
    const [red, green, blue] = context.getImageData(0, 0, 1, 1).data as unknown as [number, number, number]
    if (red > 150 && green < 100 && blue < 100) return "red"
    else if (blue > 150 && red < 100 && green < 100) return "blue"
    else if (green > 90 && red < 60 && blue < 60) return "green"
    else return `rgb(${red}, ${green}, ${blue})`
  }, framed ? VIEW : null), { timeout: 60_000 }).toBe(color)
}

async function pointInView({ browser }: OnBrowser, target: "field" | "link"): Promise<{ x: number; y: number }> {
  const { x, y, width, height } = (await browser.locator(VIEW).boundingBox())!
  return { x: Math.round(x + width / 2), y: Math.round(y + height * (target === "field" ? 0.2 : 0.8)) }
}

export async function tapInView(
  { browser, screen }: OnBrowser & { screen: Screen }, target: "field" | "link"
): Promise<void> {
  await screen.tapAt(await pointInView({ browser }, target))
}

export async function scrollInView({ browser }: OnBrowser): Promise<void> {
  const { x, y } = await pointInView({ browser }, "link")
  await browser.mouse.move(x, y)
  for (let turn = 0; turn < 5; turn++) await browser.mouse.wheel(0, 100)
}
