import { readFile } from "node:fs/promises"
import { expect } from "e2e"
import { sandboxUrl } from "../support/environment.ts"
import { pictureWidth, typeInEditor } from "../support/pages/files.ts"
import { test } from "../support/test.ts"

const LESSON_VIEW = "?context=tutorial&mode=preview"

test("Send a lesson to the assistant", async ({ ai, app, browser, files, id, screen, worktree }) => {
  const lesson = `lesson [${id}].md`
  const viewer = browser.locator(".viewer-panel")
  const sendToAi = viewer.getByRole("button", "Send to AI")
  const drawer = browser.locator(".file-browser-chat-drawer")
  const menu = drawer.getByRole("button").first()
  const link = (text: string, file: string) => `[${text}](${encodeURIComponent(file)}${LESSON_VIEW})`
  await files.write(`/${worktree}/${lesson}`, "# Say hello\n\n")
  await files.write(`/${worktree}/picture.png`, await readFile("fixtures/picture.png"))
  await files.write(`/${worktree}/start.md`, `${link("Next lesson", lesson)}, ${link("Photo", "picture.png")}`)
  await ai.script(id, [{ text: "Hello, I read your lesson.", pauseMs: 100 }])
  await ai.script(`${id}-2`, [{ text: "Here is the next lesson." }])
  await ai.script(`${id}-3`, [{ text: "word ".repeat(100), pauseMs: 100 }])

  await test.step("open a sample file and the lesson from their links", async () => {
    const follow = async (text: string) => {
      await app.open(`${sandboxUrl}/file-browser/${worktree}/start.md${LESSON_VIEW}`)
      await screen.getByRole("link", text).tap()
    }
    await follow("Photo")
    await expect.poll(() => pictureWidth({ browser }, ".viewer-content img")).toBe(120)
    await follow("Next lesson")
    await expect(screen.getByRole("heading", "Say hello")).toBeVisible()
  })

  await test.step("add an introduction and save it before sending", async () => {
    await viewer.getByRole("button", "Edit").tap()
    await expect(screen.getByRole("heading", "Say hello")).toBeHidden()
    await typeInEditor({ browser }, "Hello, I am Sam.")
    await expect(sendToAi).toBeHidden()
    await viewer.getByRole("button", "Save").tap()
    await expect(sendToAi).toBeVisible()
    expect(String(await files.read(`/${worktree}/${lesson}`))).toBe("# Say hello\n\nHello, I am Sam.")
  })

  await test.step("send it from the viewer and watch the answer arrive", async () => {
    await sendToAi.tap()
    await expect(drawer.getByText(`/worktrees/${worktree}/${lesson}`)).toBeVisible()
    await expect(drawer.getByText("Hello, I read your lesson.")).toBeVisible()
  })

  await test.step("ask a follow-up of two lines", async () => {
    const message = drawer.getByRole("textbox")
    await message.fill("Next, please")
    await message.press("Shift+Enter")
    await browser.keyboard.type(`[${id}-2]`)
    await expect(message).toHaveValue(`Next, please\n[${id}-2]`)
    await drawer.getByRole("button", "Send").tap()
    await expect(drawer.getByText("Here is the next lesson.")).toBeVisible()
  })

  await test.step("interrupt a long answer", async () => {
    await drawer.getByRole("textbox").fill(`Tell me everything [${id}-3]`)
    await drawer.getByRole("button", "Send").tap()
    await expect(drawer.getByText(/word word/)).toBeVisible()
    await drawer.getByRole("button", "Interrupt").tap()
    await expect(drawer.getByRole("button", "Send")).toBeVisible()
    expect((await drawer.getByText(/word word/).textContent())!.split(" ").length).toBeLessThan(100)
  })

  await test.step("close the chat and reopen it over the open lesson", async () => {
    await drawer.getByRole("button", "Close").tap()
    await expect(drawer).toBeHidden()
    await browser.locator(".chat-drawer-edge-btn").tap()
    await expect(drawer.getByText("Hello, I read your lesson.")).toBeVisible()
    await expect(viewer).toBeVisible()
  })

  await test.step("close the chat and the lesson, then reopen the chat with Sessions", async () => {
    await drawer.getByRole("button", "Close").tap()
    await expect(drawer).toBeHidden()
    await viewer.getByRole("button", "Close").tap()
    await browser.locator(".app-container").getByRole("button", "Sessions").tap()
    await expect(drawer.getByText("Hello, I read your lesson.")).toBeVisible()
  })

  await test.step("start a new session, then return to this one", async () => {
    await menu.tap()
    await screen.getByRole("menuitem", "New session").tap()
    await expect(drawer.getByText("Hello, I read your lesson.")).toBeHidden()
    await menu.tap()
    await screen.getByRole("menuitem", new RegExp(`/worktrees/${worktree}/`)).tap()
    await expect(drawer.getByText("Hello, I read your lesson.")).toBeVisible()
  })
})
