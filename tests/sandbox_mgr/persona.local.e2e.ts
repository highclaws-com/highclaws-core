import { expect } from "e2e"
import { sandboxUrl } from "../support/environment.ts"
import { itemRow, openConsole, pick } from "../support/pages/console.ts"
import { openHome, sendFromHome } from "../support/pages/home.ts"
import { test } from "../support/test.ts"

test("Give an assistant a persona", { tags: ["alone"] }, async ({ ai, api, app, assistants, browser, id, screen }) => {
  const personas = `${sandboxUrl}/mgr/api/v1/prompt/persona`
  const persona = `You help me plan trips ${id}. Suggest practical options.`
  const dialog = screen.getByRole("dialog", "Persona Prompt")
  const { items: before } = await api("GET", personas)
  const buddy = await assistants.add(`Buddy-${id}`)
  await ai.script(id, [{ text: "Take the train." }])

  try {
    await test.step("write it in the console and save it as a preset", async () => {
      await openConsole({ app, browser })
      await pick({ screen }, itemRow({ browser }, "AI Assistant"), "Persona Prompt")
      await dialog.getByRole("textbox").fill("word ".repeat(801))
      await expect(dialog).toContainText("801 / 800 words")
      await expect(dialog.getByRole("button", "Confirm")).toBeDisabled()
      await dialog.getByRole("textbox").fill(persona)
      await dialog.getByRole("button", "Confirm").tap()
      await expect(dialog).toBeHidden()
      await expect.poll(async () => (await api("GET", personas)).items[0].prompt).toBe(persona)
    })

    await test.step("find it in the assistant's next request", async () => {
      await openHome({ app, screen })
      await sendFromHome({ screen }, `Where should I go? [${id}]`)
      await expect(screen.getByText("Take the train.")).toBeVisible()
      expect((await ai.requests(id))[0]!.messages[0]!.content).toContain(persona)
    })

    await test.step("give the preset to another assistant", async () => {
      await openConsole({ app, browser })
      await pick({ screen }, itemRow({ browser }, "AI Assistant"), "Persona Prompt")
      await dialog.getByRole("combobox").first().tap()
      await screen.getByRole("option", buddy.display_name!).tap()
      await dialog.getByRole("combobox").last().tap()
      await screen.getByRole("option").filter({ hasText: persona }).first().tap()
      await dialog.getByRole("button", "Confirm").tap()
      await expect(dialog).toBeHidden()
      await expect.poll(async () => (await api("GET", personas)).items
        .find(({ profile_id }: { profile_id: string }) => profile_id === buddy.id).prompt).toBe(persona)
    })
  } finally {
    await api("PUT", personas, before)
  }
})
