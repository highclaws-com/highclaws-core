import { expect } from "e2e"
import { itemRow, openConsole, pick } from "../support/pages/console.ts"
import { expectPicture, tapInView } from "../support/pages/live-view.ts"
import { test } from "../support/test.ts"

test("Use the full browser view", { tags: ["alone"] }, async ({ app, browser, id, screen, tabs, website }) => {
  const red = `/${id}/red`
  const blue = `/${id}/blue`
  const list = browser.locator(".tab-item")
  const target = await tabs.open(website.url + red)

  await test.step("open the view from its icon in the console", async () => {
    await openConsole({ app, browser })
    const view = await browser.waitForPopup(() => itemRow({ browser }, "Browser").getByText("Browser").tap())
    await expectPicture({ browser }, "red")
    await view.close()
  })

  await test.step("open it from the menu", async () => {
    const view = await browser.waitForPopup(() => pick({ screen }, itemRow({ browser }, "Browser"), "Open"))
    await expect(screen.getByText(website.url + red)).toBeVisible()
    await view.close()
  })

  await test.step("jump to a tab from its icon in the console", async () => {
    await tabs.open(website.url + blue)
    await browser.waitForPopup(() => browser.locator(`a[href*="targetId=${target}"]`).tap())
    await expect(screen.getByText(website.url + red)).toBeVisible()
    await expectPicture({ browser }, "red")
  })

  await test.step("reload the page", async () => {
    const visits = (await website.visitors(red)).length
    await screen.getByRole("button", "Refresh").tap()
    await expect.poll(async () => (await website.visitors(red)).length).toBeGreaterThan(visits)
  })

  await test.step("copy its address", async () => {
    await screen.getByText(website.url + red).tap()
    await expect(screen.getByText("URL copied")).toBeVisible()
    expect(await browser.evaluate(() => navigator.clipboard.readText())).toBe(website.url + red)
  })

  await test.step("paste into the page", async () => {
    await browser.evaluate(async () => {
      await navigator.clipboard.writeText("from my clipboard")
      return null
    })
    await tapInView({ browser, screen }, "field")
    await screen.getByRole("button", "Paste").tap()
    await expect.poll(async () => (await website.state(red))?.text).toBe("from my clipboard")
  })

  await test.step("follow a link, then go back and forward", async () => {
    await tapInView({ browser, screen }, "link")
    await expectPicture({ browser }, "green")
    await screen.getByRole("button", "Back").tap()
    await expectPicture({ browser }, "red")
    await screen.getByRole("button", "Forward").tap()
    await expectPicture({ browser }, "green")
    await screen.getByRole("button", "Back").tap()
    await expectPicture({ browser }, "red")
  })

  await test.step("fill the window with the page, then go back to the normal size", async () => {
    const width = async () => (await browser.locator("iframe").boundingBox())!.width
    const normal = await width()
    await screen.getByRole("button", "Fullscreen").tap()
    await expect.poll(width).toBe(await browser.evaluate(() => innerWidth))
    await screen.getByRole("button", "Exit fullscreen").tap()
    await expect.poll(width).toBe(normal)
  })

  await test.step("switch tabs in the drawer", async () => {
    await screen.getByRole("button", "Open tabs").tap()
    await list.filter({ hasText: blue }).tap()
    await expectPicture({ browser }, "blue")
    await list.filter({ hasText: red }).tap()
    await expectPicture({ browser }, "red")
  })

  await test.step("open a new tab and close it", async () => {
    const count = (await tabs.list()).length
    await screen.getByRole("button", "New tab").tap()
    await expect(list).toHaveCount(count + 1)
    await browser.locator(".tab-item:has-text('google.com') .close-tab").tap()
    await expect(list).toHaveCount(count)
  })

  await test.step("close the drawer and keep the pages open", async () => {
    await screen.getByRole("button", "Close drawer").tap()
    await expect(list).toHaveCount(0)
    expect(await tabs.list(`/${id}/`)).toHaveLength(2)
  })
})
