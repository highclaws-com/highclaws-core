import { expect } from "e2e"
import { confirm, itemRow, openConsole, pick } from "../support/pages/console.ts"
import { test } from "../support/test.ts"

test("Close all tabs", { tags: ["alone"] }, async ({ app, browser, id, screen, tabs, website }) => {
  for (const color of ["red", "blue"]) await tabs.open(`${website.url}/${id}/${color}`)
  await openConsole({ app, browser })
  await pick({ screen }, itemRow({ browser }, "Browser"), "Close All Tabs")
  await confirm({ screen }, "Close All Tabs")
  await expect.poll(async () => (await tabs.list()).map(({ url }) => url), { timeout: 30_000 }).toHaveLength(1)
  expect(await tabs.list(`/${id}/`)).toEqual([])
})
