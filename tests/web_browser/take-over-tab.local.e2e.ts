import { expect } from "e2e"
import { openHome, sendFromHome } from "../support/pages/home.ts"
import { expectPicture, scrollInView, tapInView } from "../support/pages/live-view.ts"
import { test } from "../support/test.ts"

test("Take over a browser tab", { tags: ["alone"] }, async ({ ai, app, browser, id, screen, tabs, website }) => {
  const path = `/${id}/red`
  await ai.script(id, [tabs.browse(id, `open ${website.url}${path}`), { text: "Please fill in the field." }])
  await ai.script(`${id}-2`, [tabs.browse(id, "press Enter"), { text: "Thank you, I went on." }])

  await test.step("get asked for help by the assistant", async () => {
    await openHome({ app, screen })
    await sendFromHome({ screen }, `Order more paint [${id}]`)
    await expect(screen.getByText("Please fill in the field.")).toBeVisible({ timeout: 60_000 })
  })

  await test.step("open the tab in the Browser drawer", async () => {
    await screen.getByRole("button", /Browser/).tap()
    await browser.locator(".tab-title").filter({ hasText: path }).tap()
    await expectPicture({ browser }, "red")
  })

  await test.step("type into the page through the live view", async () => {
    await tapInView({ browser, screen }, "field")
    await browser.keyboard.type("code 482913")
    await expect.poll(async () => (await website.state(path))?.text).toBe("code 482913")
  })

  await test.step("scroll the page", async () => {
    await scrollInView({ browser })
    await expectPicture({ browser }, "blue")
  })

  await test.step("tell the assistant to go on in the tab", async () => {
    await sendFromHome({ screen }, `I did it [${id}-2]`)
    await expectPicture({ browser }, "green")
    await expect.poll(async () => (await website.state(`/${id}/green`))?.text).toBe("code 482913")
  })
})
