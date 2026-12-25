import { readFile } from "node:fs/promises"
import { expect } from "e2e"
import { pictureWidth } from "../support/pages/files.ts"
import { openHome, sendFromHome } from "../support/pages/home.ts"
import { test } from "../support/test.ts"

test("Save an answer as a file", async ({ ai, app, browser, files, id, screen, worktree }) => {
  const path = `/worktrees/${worktree}/packing-list.md`
  const drawer = browser.locator("aside").filter({ hasText: "Files" })
  const jacket = screen.getByRole("listitem").filter({ hasText: "Rain jacket" })
  await ai.script(id, [
    { tool: "write_file", arguments: { path, content: "# Packing list\n\n- Rain jacket\n" } },
    { text: "I saved the list." }
  ])
  await ai.script(`${id}-2`, [
    { tool: "patch", arguments: { path, old_string: "- Rain jacket", new_string: "- [ ] Rain jacket" } },
    { text: "Now it is a checklist." }
  ])

  await test.step("ask for a file", async () => {
    await openHome({ app, screen })
    await sendFromHome({ screen }, `Save the packing list [${id}]`)
    await expect(screen.getByText("I saved the list.")).toBeVisible()
    await expect(browser.locator(".tool.done").getByText("write_file")).toBeVisible()
    expect(String(await files.read(`/${worktree}/packing-list.md`))).toContain("Rain jacket")
  })

  await test.step("find it in the Files drawer, next to a picture", async () => {
    await screen.getByRole("button", /Files/).tap()
    await browser.locator(".files .file-name").filter({ hasText: worktree }).tap()
    await expect(browser.locator(".files .file-name")).toHaveText(["packing-list.md"])
    await files.write(`/${worktree}/picture.png`, await readFile("fixtures/picture.png"))
    await drawer.getByRole("button", /Refresh|↻/).tap()
    await browser.locator(".files .file-name").filter({ hasText: "picture.png" }).tap()
    await expect.poll(() => pictureWidth({ browser }, ".file-peek img")).toBe(120)
    await drawer.getByRole("button", /Up/).tap()
    await browser.locator(".files .file-name").filter({ hasText: worktree }).tap()
  })

  await test.step("open it", async () => {
    const viewer = await browser.waitForPopup(() => browser.locator(".files").getByText("packing-list.md").tap())
    await expect(screen.getByRole("heading", "Packing list")).toBeVisible()
    await expect(jacket).toHaveText("Rain jacket")
    await viewer.close()
  })

  await test.step("ask for a change and open it again", async () => {
    await sendFromHome({ screen }, `Turn it into a checklist [${id}-2]`)
    await expect(screen.getByText("Now it is a checklist.")).toBeVisible()
    const viewer = await browser.waitForPopup(() => browser.locator(".files").getByText("packing-list.md").tap())
    await expect(jacket).toHaveText("[ ] Rain jacket")
    await viewer.close()
  })

  await test.step("make the drawer wider, reset it and close it", async () => {
    const grip = drawer.getByRole("separator")
    const width = async () => Math.round((await drawer.boundingBox())!.width)
    const normal = await width()
    const { x, y } = (await grip.boundingBox())!
    await browser.mouse.move(x + 1, y + 100)
    await browser.mouse.down()
    await browser.mouse.move(x - 99, y + 100)
    await browser.mouse.up()
    expect(await width()).toBe(normal + 100)
    await grip.doubleTap()
    expect(await width()).toBe(normal)
    await drawer.getByRole("button", /Close|✕/).tap()
    await expect(drawer).toBeHidden()
  })
})
