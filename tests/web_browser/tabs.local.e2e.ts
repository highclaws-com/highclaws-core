import { expect } from "e2e"
import { openHome } from "../support/pages/home.ts"
import { expectPicture } from "../support/pages/live-view.ts"
import { test } from "../support/test.ts"

test("Open, switch and close browser tabs", { tags: ["alone"] }, async ({
  app, browser, id, screen, tabs, website
}) => {
  const header = browser.locator(".drawer-head")
  const tab = (text: string) => browser.locator(".tab").filter({ hasText: text })
  for (const color of ["red", "blue"]) await tabs.open(`${website.url}/${id}/${color}`)

  await test.step("switch between two tabs", async () => {
    await openHome({ app, screen })
    await screen.getByRole("button", /Browser/).tap()
    await tab(`/${id}/red`).getByRole("button").first().tap()
    await expectPicture({ browser }, "red")
    await tab(`/${id}/blue`).getByRole("button").first().tap()
    await expectPicture({ browser }, "blue")
  })

  await test.step("refresh the list to see tabs opened elsewhere", async () => {
    for (const color of ["gold", "pink", "teal"]) await tabs.open(`${website.url}/${id}/${color}`)
    await expect(tab(`/${id}/teal`)).toBeHidden()
    await header.getByRole("button", "↻").tap()
    await expect(tab(`/${id}/teal`)).toBeVisible()
  })

  await test.step("scroll to a tab that does not fit", async () => {
    const strip = browser.locator(".tabs")
    const distance = (await tab(`/${id}/red`).boundingBox())!.x - (await strip.boundingBox())!.x
    await expect(tab(`/${id}/red`)).not.toBeInViewport()
    await strip.hover()
    await browser.mouse.wheel(0, distance)
    await expect(tab(`/${id}/red`)).toBeInViewport()
  })

  await test.step("close one of them", async () => {
    await tab(`/${id}/blue`).getByRole("button", "✕").tap()
    await expect(tab(`/${id}/blue`)).toBeHidden()
    expect(await tabs.list(`/${id}/`)).toHaveLength(4)
  })

  await test.step("open a new tab", async () => {
    const count = (await tabs.list()).length
    await browser.locator(".tab-new").tap()
    await expect(browser.locator(".tab")).toHaveCount(count + 1)
    await tabs.close("google.com")
  })

  await test.step("close the drawer and keep the tabs", async () => {
    await header.getByRole("button", "✕").tap()
    await expect(header).toBeHidden()
    expect(await tabs.list(`/${id}/`)).toHaveLength(4)
  })
})
