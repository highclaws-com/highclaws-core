import { expect } from "e2e"
import { openHome, sendFromHome, talkTo } from "../support/pages/home.ts"
import { test } from "../support/test.ts"

test("Teach a preference", { tags: ["alone"] }, async ({ ai, app, assistants, browser, id, screen }) => {
  const name = `Buddy-${id}`
  const preference = `Prefers scenic train trips ${id}`
  const instructions = async (request: string) => (await ai.requests(request))[0]!.messages[0]!.content
  const chat = browser.locator(".note").filter({ hasText: `Chat ${id}-2` })
  await assistants.add(name)
  await ai.script(id, [
    { tool: "memory", arguments: { target: "user", operations: [{ action: "add", content: preference }] } },
    { text: "I will remember that." }
  ])
  await ai.script(`${id}-2`, [{ text: "Take the coast line." }])
  await ai.script(`${id}-3`, [{ text: "How do you like to travel?" }])

  await test.step("tell one assistant", async () => {
    await openHome({ app, screen })
    await talkTo({ browser, screen }, name)
    await sendFromHome({ screen }, `I like scenic train trips [${id}]`)
    await expect(screen.getByText("I will remember that.")).toBeVisible()
  })

  await test.step("find it in that assistant's new chat", async () => {
    await screen.getByRole("button", /New chat/).tap()
    await sendFromHome({ screen }, `Plan a day out [${id}-2]`)
    await expect(screen.getByText("Take the coast line.")).toBeVisible()
    expect(await instructions(`${id}-2`)).toContain(preference)
    await expect(chat).toBeVisible()
  })

  await test.step("find it unknown to another assistant, who has chats of its own", async () => {
    await talkTo({ browser, screen }, "Default_Assistant")
    await sendFromHome({ screen }, `Plan a day out [${id}-3]`)
    await expect(screen.getByText("How do you like to travel?")).toBeVisible()
    expect(await instructions(`${id}-3`)).not.toContain(preference)
    await expect(chat).toBeHidden()
  })
})
