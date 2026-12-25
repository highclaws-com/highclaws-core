import { itemRow, openConsole, pick } from "../support/pages/console.ts"
import { expectPicture } from "../support/pages/live-view.ts"
import { test } from "../support/test.ts"

test("Watch the raw stream", { tags: ["alone"] }, async ({ app, browser, id, screen, tabs, website }) => {
  await tabs.open(`${website.url}/${id}/red`)
  await openConsole({ app, browser })
  await browser.waitForPopup(() => pick({ screen }, itemRow({ browser }, "Browser"), "Raw Stream"))
  await expectPicture({ browser }, "red", { framed: false })
})
