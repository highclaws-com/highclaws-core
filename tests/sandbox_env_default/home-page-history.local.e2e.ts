import { expect } from "e2e"
import { apiFor } from "../support/api.ts"
import { ASSISTANT_KEY } from "../support/assistants.ts"
import { sandboxUrl, token } from "../support/environment.ts"
import { openHome } from "../support/pages/home.ts"
import { test } from "../support/test.ts"

const api = apiFor(token, ASSISTANT_KEY)
const sessions = `${sandboxUrl}/openai-endpoint/api/sessions`

async function createChat(title: string): Promise<string> {
  return (await api("POST", sessions, { title })).session.id
}

test("Scroll up to older messages on the Home Page", async ({ app, browser, chats, id, screen }) => {
  const messages = browser.locator(".msg.user")
  const message = (number: number) => messages.filter({ hasText: `Message ${number} of ${id}` })
  const chat = await createChat(`Long chat ${id}`)
  for (let number = 1; number <= 30; number++) {
    await api("POST", `${sessions}/${chat}/chat`, { message: `Message ${number} of ${id}` })
  }

  await test.step("open the chat at its newest message", async () => {
    await openHome({ app, screen })
    await browser.locator(".note").filter({ hasText: `Long chat ${id}` }).tap()
    await expect(message(30)).toBeInViewport()
    await expect(messages).toHaveCount(25)
  })

  await test.step("scroll up and keep the same message on screen", async () => {
    const top = async () => (await message(8).boundingBox())!.y
    await browser.evaluate(() => document.querySelector(".log")!.scrollTop = 200)
    const before = await top()
    await expect(messages).toHaveCount(30)
    expect(Math.abs(await top() - before)).toBeLessThan(5)
  })

  await test.step("scroll to the first message", async () => {
    await browser.locator(".log").scrollTo("top")
    await expect(message(1)).toBeInViewport()
    await expect(messages).toHaveCount(30)
  })
})

test("Load more chats on the Home Page", { tags: ["alone"] }, async ({ app, browser, chats, id, screen }) => {
  const oldest = browser.locator(".note").filter({ hasText: `Chat 1 of ${id}` })
  const newest = browser.locator(".note").filter({ hasText: `Chat 21 of ${id}` })
  for (let number = 1; number <= 21; number++) await createChat(`Chat ${number} of ${id}`)

  await test.step("see only the newest chats", async () => {
    await openHome({ app, screen })
    await expect(newest).toBeVisible()
    await expect(oldest).toBeHidden()
  })

  await test.step("load more", async () => {
    await screen.getByRole("button", "Load more").tap()
    await expect(oldest).toBeVisible()
    await expect(newest).toHaveCount(1)
  })
})
