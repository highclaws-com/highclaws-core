import { expect } from "e2e"
import { openHome, sendFromHome } from "../support/pages/home.ts"
import { test } from "../support/test.ts"

test("Chat on the Home Page", async ({ ai, app, browser, id, screen }) => {
  const chat = browser.locator(".note").filter({ hasText: `Chat ${id}` })
  const pinned = browser.locator(".note.pinned").filter({ hasText: `Chat ${id}` })
  await ai.script(id, [{ text: "The first answer." }])
  await ai.script(`${id}-2`, [{ text: "The second answer." }])
  await ai.script(`${id}-3`, [{ text: "word ".repeat(200), pauseMs: 100 }])
  await ai.script(`${id}-4`, [{ text: "The last answer." }])

  await test.step("send a message of two lines and read the answer", async () => {
    const message = screen.getByPlaceholder(/^Message /)
    await openHome({ app, screen })
    await message.fill("Hello")
    await message.press("Shift+Enter")
    await browser.keyboard.type(`[${id}]`)
    await message.press("Enter")
    await expect(screen.getByText("The first answer.")).toBeVisible()
    await expect(chat).toBeVisible()
    expect((await ai.requests(id))[0]!.messages.at(-1)!.content).toContain(`Hello\n[${id}]`)
  })

  await test.step("ask a follow-up in the same chat", async () => {
    await sendFromHome({ screen }, `And now? [${id}-2]`)
    await expect(screen.getByText("The second answer.")).toBeVisible()
    const [request] = await ai.requests(`${id}-2`)
    expect(request!.messages.map(({ content }) => content)).toEqual(
      expect.arrayContaining([expect.stringContaining(`[${id}]`), "The first answer."])
    )
  })

  await test.step("stop a long answer", async () => {
    await sendFromHome({ screen }, `Count [${id}-3]`)
    await expect(screen.getByText(/word word/)).toBeVisible()
    await screen.getByRole("button", /Stop/).tap()
    await expect(screen.getByRole("button", /^Send/)).toBeVisible()
    const words = (await screen.getByText(/word word/).textContent())!.split(" ").length
    expect(words).toBeLessThan(200)
  })

  await test.step("pin the chat, then reopen it after a reload and go on", async () => {
    await chat.hover()
    await chat.getByRole("button", "📍").tap()
    await expect(pinned).toBeVisible()
    await browser.reload()
    await expect(screen.getByText("The first answer.")).toBeHidden()
    await chat.tap()
    await expect(screen.getByText("The first answer.")).toBeVisible()
    await expect(screen.getByText("The second answer.")).toBeVisible()
    await sendFromHome({ screen }, `Are we done? [${id}-4]`)
    await expect(screen.getByText("The last answer.")).toBeVisible()
    const contents = (await ai.requests(`${id}-4`))[0]!.messages.map(({ content }) => content)
    expect(contents).toContain("The first answer.")
  })

  await test.step("unpin it", async () => {
    await chat.hover()
    await chat.getByRole("button", "📌").tap()
    await expect(pinned).toBeHidden()
    await expect(chat).toBeVisible()
  })

  await test.step("delete the chat", async () => {
    await browser.onDialog("accept")
    await chat.hover()
    await chat.getByRole("button", "🗑️").tap()
    await expect(chat).toBeHidden()
  })
})
