import { expect } from "e2e"
import { sandboxUrl } from "../support/environment.ts"
import { confirm, create, itemRow, openConsole, pick, sandboxRow } from "../support/pages/console.ts"
import { test as base } from "../support/test.ts"

const test = base.extend<{ worktrees: () => Promise<string[]> }>({
  worktrees: async ({ api, id }, use) => {
    const own = async () => (await api("GET", `${sandboxUrl}/mgr/api/v1/disks`)).disks
      .map(({ name }: { name: string }) => name).filter((name: string) => name.startsWith(id))
    await use(own)
    for (const name of await own()) await api("DELETE", `${sandboxUrl}/mgr/api/v1/disk/${name}`)
  }
})

test("Create, clone and delete a worktree", async ({ app, browser, files, id, screen, worktrees }) => {
  const original = `${id}-a`
  const clone = `${id}-b`
  const renamed = `${id}-c`
  const note = async (worktree: string) => String(await files.read(`/${worktree}/note.txt`))

  await test.step("create a worktree", async () => {
    await openConsole({ app, browser })
    await pick({ screen }, sandboxRow({ browser }), "Data Space", "Create Worktree")
    await create({ screen }, "Create Worktree", original)
    await expect(itemRow({ browser }, original)).toBeVisible()
  })

  await test.step("clone it and change only the clone", async () => {
    await files.write(`/${original}/note.txt`, "before")
    await pick({ screen }, itemRow({ browser }, original), "Clone Worktree")
    await create({ screen }, "Clone Worktree", clone)
    await expect(itemRow({ browser }, clone)).toBeVisible()
    expect(await note(clone)).toBe("before")
    await files.write(`/${clone}/note.txt`, "after")
    expect(await note(clone)).toBe("after")
    expect(await note(original)).toBe("before")
  })

  await test.step("rename the clone", async () => {
    await itemRow({ browser }, clone).getByText(clone).tap()
    await browser.locator(".editable-input").fill(renamed)
    await browser.locator(".editable-input").press("Enter")
    await expect(itemRow({ browser }, renamed)).toBeVisible()
    expect(await note(renamed)).toBe("after")
  })

  await test.step("delete both", async () => {
    for (const name of [renamed, original]) {
      await pick({ screen }, itemRow({ browser }, name), "Delete Worktree")
      await confirm({ screen }, "Delete Worktree")
      await expect(itemRow({ browser }, name)).toBeHidden()
    }
    expect(await worktrees()).toEqual([])
  })
})
