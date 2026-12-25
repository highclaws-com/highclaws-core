import { expect } from "e2e"
import { sandboxUrl } from "../support/environment.ts"
import { entry, openFolder, rename, select, tool } from "../support/pages/files.ts"
import { expectResults } from "../support/pages/search.ts"
import { test } from "../support/test.ts"

test("Tag a file and find it by its tag", async ({ api, app, browser, files, id, screen, worktree }) => {
  const dialog = screen.getByRole("dialog", "Path tags")
  const refusal = browser.locator(".dialog-hint-error")
  await files.write(`/${worktree}/packing.txt`, "Bring a rain jacket.")
  await files.write(`/${worktree}/soup.txt`, "Chop the onions.")

  await test.step("refuse tags that break the rules", async () => {
    await openFolder({ app }, worktree)
    await select({ browser }, "packing.txt")
    await tool({ browser }, "tags").tap()
    for (const tags of ["a-very-long-tag-name", "one, two, three, four", "Summer"]) {
      await dialog.getByRole("textbox").fill(tags)
      await expect(refusal).toBeHidden()
      await dialog.getByRole("button", "Save").tap()
      await expect(refusal).toBeVisible()
    }
  })

  await test.step("save three tags", async () => {
    await dialog.getByRole("textbox").fill(`${id}, summer, travel`)
    await dialog.getByRole("button", "Save").tap()
    await expect(entry({ browser }, "packing.txt")).toContainText(`${id} summer travel`)
    await expect(entry({ browser }, "soup.txt")).toHaveText("soup.txt")
  })

  await test.step("search for one of them", async () => {
    await expectResults({ browser, screen }, `[${id}]`, [`/${worktree}/packing.txt`])
  })

  await test.step("rename the file, which loses its tags", async () => {
    await openFolder({ app }, worktree)
    await rename({ browser, screen }, "packing.txt", "list.txt")
    await api("PUT", `${sandboxUrl}/search-api/api/v1/tags`, { path: `/${worktree}/soup.txt`, path_tags: ["dinner"] })
    await screen.getByRole("button", "Refresh").tap()
    await expect(entry({ browser }, "soup.txt")).toContainText("dinner")
    await expect(entry({ browser }, "list.txt")).toHaveText("list.txt")
  })
})
