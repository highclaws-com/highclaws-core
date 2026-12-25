import { expect } from "e2e"
import { entry, openFolder, typeInEditor } from "../support/pages/files.ts"
import { test } from "../support/test.ts"

const FUEL = String.raw`# Road trip fuel

Each leg uses $L = \frac{d}{e}$ liters. A tank lasts \(\frac{t}{u}\) hours.

$$
\frac{p}{q}
$$

\[
\frac{v}{w}
\]
`

test("Preview and edit Markdown with math", async ({ app, browser, files, screen, worktree }) => {
  const path = `/${worktree}/fuel.md`
  const preview = browser.locator(".markdown-body")
  await files.write(path, FUEL)

  await test.step("read the preview", async () => {
    await openFolder({ app }, worktree)
    await entry({ browser }, "fuel.md").doubleTap()
    await expect(preview.getByRole("heading", "Road trip fuel")).toBeVisible()
    await expect(preview).not.toContainText("\\frac")
    await expect(browser.locator(".markdown-body mjx-container")).toHaveCount(4)
  })

  await test.step("edit it in the split view and save", async () => {
    await screen.getByRole("button", "Split").tap()
    await typeInEditor({ browser }, "## Costs")
    await expect(preview.getByRole("heading", "Costs")).toBeVisible()
    await screen.getByRole("button", "Save").tap()
    await expect(screen.getByRole("button", "Save")).toBeHidden()
    expect(String(await files.read(path))).toContain("## Costs")
  })
})
