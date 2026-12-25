import { readFile } from "node:fs/promises"
import { expect } from "e2e"
import { sandboxUrl } from "../support/environment.ts"
import { openFolder, rename } from "../support/pages/files.ts"
import { expectResults } from "../support/pages/search.ts"
import { test } from "../support/test.ts"

test("Search files by words and by meaning", async ({ api, app, browser, files, id, screen, worktree }) => {
  const word = `x${id.slice(2)}`
  const soup = `soup-${id}.txt`
  const box = screen.getByPlaceholder("Search local files")
  const paths = browser.locator(".dropdown-item .result-path")
  const contents = {
    "packing.txt": `Bring a rain jacket and waterproof boots. ${word}`,
    "picture.png": await readFile("fixtures/picture.png"),
    [soup]: "Chop the onions, then simmer the tomatoes for an hour.",
    "route.md": "Take the highway to the coast."
  }
  for (const [name, content] of Object.entries(contents)) {
    await files.write(`/${worktree}/${name}`, content)
    await api("PUT", `${sandboxUrl}/search-api/api/v1/tags`, { path: `/${worktree}/${name}`, path_tags: [id] })
  }

  await test.step("find files by a word in them and in their name", async () => {
    await openFolder({ app }, worktree)
    await expectResults({ browser, screen }, `/keywords ${word}`, [`/${worktree}/packing.txt`])
    await expectResults({ browser, screen }, `/keywords soup [${id}]`, [`/${worktree}/${soup}`])
  })

  await test.step("find no file for a word that is in none", async () => {
    await box.fill(`/keywords cooking [${id}]`)
    await expect(screen.getByText("No results yet")).toBeVisible()
  })

  await test.step("find a file by its meaning, best match first", async () => {
    await box.fill(`/semantic cooking a meal [${id}]`)
    await expect(paths.first()).toHaveText(`/${worktree}/${soup}`)
  })

  await test.step("search both ways without a command", async () => {
    await box.fill(word)
    await expect(paths.first()).toHaveText(`/${worktree}/packing.txt`)
    await box.fill(`cooking a meal [${id}]`)
    await expect(paths.first()).toHaveText(`/${worktree}/${soup}`)
  })

  await test.step("clear the search and see how each file is indexed", async () => {
    await browser.locator(".clear-btn").tap()
    await expect(box).toHaveValue("")
    await expect(paths).toHaveCount(0)
    await screen.getByRole("button", "Refresh").tap()
    const states = { "packing.txt": "File indexed", "picture.png": "Filename indexed" }
    for (const [name, state] of Object.entries(states)) {
      await browser.locator(`.name-cell:has-text("${name}") .pi-book`).hover()
      await expect(screen.getByRole("tooltip")).toHaveText(state)
    }
  })

  await test.step("search by the name and by the ending of a file", async () => {
    await expectResults({ browser, screen }, `[filename:${soup}]`, [`/${worktree}/${soup}`])
    await expectResults({ browser, screen }, `[ext:.md] [${id}]`, [`/${worktree}/route.md`])
  })

  await test.step("open the result", async () => {
    await paths.first().tap()
    await expect(browser.locator(".viewer-title")).toContainText("route.md")
  })
})

test("Find a renamed file only by its new name", async ({ app, browser, files, id, screen, worktree }) => {
  const word = `x${id.slice(2)}`
  await files.write(`/${worktree}/old.txt`, `Bring a rain jacket. ${word}`)

  await test.step("find the file", async () => {
    await openFolder({ app }, worktree)
    await expectResults({ browser, screen }, `/keywords ${word}`, [`/${worktree}/old.txt`])
  })

  await test.step("rename it and find it again", async () => {
    await openFolder({ app }, worktree)
    await rename({ browser, screen }, "old.txt", "new.txt")
    await expectResults({ browser, screen }, `/keywords ${word}`, [`/${worktree}/new.txt`])
  })
})
