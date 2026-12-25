import { expect } from "e2e"
import { asAgent } from "../support/containers.ts"
import { openHome, sendFromHome } from "../support/pages/home.ts"
import { test as base } from "../support/test.ts"

const test = base.extend<{ uploads: void }>({
  uploads: async ({ id }, use) => {
    await use()
    await asAgent("sh", "-c", `rm -f /worktrees/uploads/*${id}.txt`)
  }
})

test("Attach a file to a message", async ({ ai, app, browser, id, screen, uploads }) => {
  const name = `itinerary-${id}.txt`
  const wrong = `wrong-${name}`
  const tag = (text: string) => browser.locator(".file-tag").filter({ hasText: `📎 ${text}` })
  await ai.script(id, [
    { tool: "read_file", arguments: { path: `/worktrees/uploads/${name}` } },
    { text: "Your trip goes to Lisbon." }
  ])

  await test.step("attach one file with the paperclip and drop another", async () => {
    await openHome({ app, screen })
    await browser.locator(".attach input").setInputFiles({
      name, mimeType: "text/plain", buffer: Buffer.from("Day one: Lisbon")
    })
    await browser.evaluate((dropped: string) => {
      const dataTransfer = new DataTransfer()
      dataTransfer.items.add(new File(["Day one: Rome"], dropped))
      document.querySelector(".composer")!.dispatchEvent(new DragEvent("drop", { dataTransfer, bubbles: true }))
      return null
    }, wrong)
    for (const file of [name, wrong]) await expect(tag(file)).toContainText("✔️")
  })

  await test.step("preview both and remove the wrong one", async () => {
    for (const [file, city] of [[name, "Lisbon"], [wrong, "Rome"]] as const) {
      const preview = await browser.waitForPopup(() => tag(file).getByRole("link").tap())
      await expect(browser.locator(".monaco-editor .view-lines")).toContainText(city)
      await preview.close()
    }
    await tag(wrong).getByRole("button").tap()
    await expect(browser.locator(".file-tag")).toHaveCount(1)
  })

  await test.step("send it and see the assistant read it", async () => {
    await sendFromHome({ screen }, `Where do we go? [${id}]`)
    await expect(screen.getByText("Your trip goes to Lisbon.")).toBeVisible()
    await expect(browser.locator(".msg.user")).toContainText(`Attached file: /worktrees/uploads/${name}`)
    await expect(browser.locator(".msg.user")).not.toContainText(wrong)
    const answered = (await ai.requests(id)).at(-1)!
    expect(answered.messages.at(-1)!.content).toContain("Day one: Lisbon")
  })
})
