import { expect } from "e2e"
import { entry, openFolder, rename, select, tool } from "../support/pages/files.ts"
import { test } from "../support/test.ts"

test("Copy, move, rename and delete a file", async ({ app, browser, files, screen, worktree }) => {
  const parent = screen.getByRole("button", "..")
  const read = async (path: string) => String(await files.read(`/${worktree}/${path}`))
  await files.createFolder(`/${worktree}`, "trip")
  await files.write(`/${worktree}/trip/plan.txt`, "Pack a rain jacket")

  await test.step("copy it to the folder above", async () => {
    await openFolder({ app }, `${worktree}/trip`)
    await select({ browser }, "plan.txt")
    await tool({ browser }, "copy").tap()
    await parent.doubleTap()
    await tool({ browser }, "clipboard").tap()
    await expect(entry({ browser }, "plan.txt")).toBeVisible()
    expect(await read("plan.txt")).toBe("Pack a rain jacket")
    expect(await read("trip/plan.txt")).toBe("Pack a rain jacket")
  })

  await test.step("rename the copy", async () => {
    await rename({ browser, screen }, "plan.txt", "packing.txt")
    await expect(entry({ browser }, "plan.txt")).toBeHidden()
  })

  await test.step("move the copy into the folder", async () => {
    await select({ browser }, "packing.txt")
    await tool({ browser }, "file-export").tap()
    await entry({ browser }, "trip").doubleTap()
    await tool({ browser }, "clipboard").tap()
    await expect(entry({ browser }, "packing.txt")).toBeVisible()
    expect(await files.names(`/${worktree}/trip`)).toEqual(["packing.txt", "plan.txt"])
  })

  await test.step("delete the original", async () => {
    await select({ browser }, "plan.txt")
    await tool({ browser }, "trash").tap()
    await screen.getByRole("alertdialog", "Delete").getByRole("button", "Yes").tap()
    await expect(entry({ browser }, "plan.txt")).toBeHidden()
    expect(await files.names(`/${worktree}/trip`)).toEqual(["packing.txt"])
  })

  await test.step("go back up with the path at the top", async () => {
    await browser.locator(".path-breadcrumb").getByText(worktree).tap()
    await expect(entry({ browser }, "trip")).toBeVisible()
  })
})
