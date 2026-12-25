import { expect } from "e2e"
import { sandboxUrl } from "../support/environment.ts"
import { expectPicture } from "../support/pages/live-view.ts"
import { openHome, sendFromHome } from "../support/pages/home.ts"
import { test } from "../support/test.ts"

test("Watch the assistant browse", { tags: ["alone"] }, async ({ ai, app, browser, id, screen, tabs, website }) => {
  await ai.script(id, [tabs.browse(id, `open ${website.url}/${id}/red`), { text: "The page is open." }])
  await ai.script(`${id}-2`, [
    tabs.browse(id, "fill input sundial"),
    tabs.browse(id, "press Enter"),
    tabs.browse(id, "tab list --json"),
    { text: "I searched for sundial." }
  ])

  await test.step("ask the assistant to open a page", async () => {
    await openHome({ app, screen })
    await sendFromHome({ screen }, `Open the page [${id}]`)
    await expect(screen.getByText("The page is open.")).toBeVisible({ timeout: 60_000 })
  })

  await test.step("find the tab and its live picture", async () => {
    await screen.getByRole("button", /Browser/).tap()
    await browser.locator(".tab-title").filter({ hasText: `/${id}/red` }).tap()
    await expectPicture({ browser }, "red")
  })

  await test.step("watch it type into the page and submit it", async () => {
    await sendFromHome({ screen }, `Search for sundial [${id}-2]`)
    await expectPicture({ browser }, "green")
    await expect.poll(async () => (await website.state(`/${id}/green`))?.text).toBe("sundial")
    await expect(screen.getByText("I searched for sundial.")).toBeVisible({ timeout: 60_000 })
  })

  await test.step("open the tab from the link in a reply", async () => {
    const list = (await ai.requests(`${id}-2`)).at(-1)!.messages.at(-1)!.content
    const target = list.match(/"active\W+true.*?targetId\W+(\w+)/)![1]
    await ai.script(`${id}-3`, [{ text: `Here is [my tab](${sandboxUrl}/web-browser/?targetId=${target}).` }])
    await tabs.open(`${website.url}/${id}/blue`)
    await sendFromHome({ screen }, `Send me a link to it [${id}-3]`)
    await browser.waitForPopup(() => screen.getByRole("link", "my tab").tap())
    await expectPicture({ browser }, "green")
  })
})
