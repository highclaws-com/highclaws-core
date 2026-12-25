import { expect } from "e2e"
import { sandboxUrl } from "../support/environment.ts"
import { openHome, sendFromHome } from "../support/pages/home.ts"
import { test } from "../support/test.ts"

test("Host a private site", { tags: ["alone"] }, async ({ ai, app, browser, homePage, id, screen }) => {
  const heading = screen.getByRole("heading", "Sunny Kitchen")
  await ai.script(id, [
    { tool: "write_file", arguments: { path: `${homePage}/recipes/index.html`, content: "<h1>Sunny Kitchen</h1>" } },
    { text: "Your recipes are online." }
  ])

  await test.step("ask the assistant to host a page", async () => {
    await openHome({ app, screen })
    await sendFromHome({ screen }, `Host my recipes at /recipes/ [${id}]`)
    await expect(screen.getByText("Your recipes are online.")).toBeVisible()
  })

  await test.step("open it while signed in", async () => {
    await app.open(`${sandboxUrl}/recipes/`)
    await expect(heading).toBeVisible()
  })

  await test.step("get the sign-in page while signed out", async () => {
    await browser.clearCookies()
    await app.open(`${sandboxUrl}/recipes/`)
    await expect(browser).toHaveURL(/\/u\/login\?next=/)
    await expect(heading).toBeHidden()
  })
})
