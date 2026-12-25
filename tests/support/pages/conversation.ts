import type { WebFixtures } from "@e2e-dev/web"
import { expect, type Screen } from "e2e"
import type { Files } from "../files.ts"
import { test } from "../test.ts"
import { openHome, sendFromHome } from "./home.ts"

type Page = Pick<WebFixtures, "app" | "browser"> & { screen: Screen }

export async function expectRealAnswers(
  { app, browser, screen }: Page, { files, url, worktree }: { files: Files; url?: string; worktree: string }
): Promise<void> {
  const ask = async (question: string, answer: RegExp) => {
    await sendFromHome({ screen }, question)
    await expect(browser.locator(".msg.agent .md").last()).toContainText(answer, { timeout: 120_000 })
    await expect(screen.getByRole("button", /^Send/)).toBeVisible({ timeout: 120_000 })
  }

  await test.step("get an answer", async () => {
    await openHome({ app, screen }, url)
    await ask(`[${worktree}] What is 17 + 25? Reply with only the number.`, /\b42\b/)
  })

  await test.step("get a follow-up answer that needs the first one", () =>
    ask("Add 8 to that result. Reply with only the number.", /\b50\b/))

  await test.step("get an answer that needs a file", async () => {
    const word = `word${worktree.slice(2)}`
    await files.write(`/${worktree}/word.txt`, word)
    await ask(`Read the file /worktrees/${worktree}/word.txt and reply with only its content.`, new RegExp(word))
  })
}
