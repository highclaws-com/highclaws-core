import { expect } from "e2e"
import { startConnection } from "../support/pages/connections.ts"
import { openHome, sendFromHome } from "../support/pages/home.ts"
import { test } from "../support/test.ts"

const PROTOCOLS = { "Chat Completions": "/v1/chat/completions", "Responses": "/v1/responses" }

test("Connect an OpenAI-compatible API", { tags: ["alone"], timeout: 300_000 }, async ({
  ai, app, assistants, browser, connections, id, publicAi, screen
}) => {
  const open = () => startConnection({ app, screen }, "Models", "OpenAI-compatible")

  await test.step("see a private address refused", async () => {
    const dialog = await open()
    await dialog.getByLabel("Base URL").fill(`${ai.url}/v1`)
    await dialog.getByLabel("API Token").fill("sk-mock-key")
    await dialog.getByLabel("Default Model ID").fill("mock-second")
    await dialog.getByRole("button", "Test Connection").tap()
    await expect(dialog).toContainText("Deny: Private Range")
  })

  await test.step("see the API's own error for a model it does not have", async () => {
    const dialog = await open()
    await dialog.getByLabel("Base URL").fill(`${publicAi}/v1`)
    await dialog.getByLabel("API Token").fill("sk-mock-key")
    await dialog.getByLabel("Default Model ID").fill("no-such-model")
    await dialog.getByRole("button", "Test Connection").tap()
    await expect(dialog).toContainText("The mock has no model no-such-model")
  })

  for (const [index, [protocol, path]] of Object.entries(PROTOCOLS).entries()) {
    const request = `${id}-${index + 1}`
    await ai.script(request, [
      { tool: "terminal", arguments: { command: "echo from the terminal" } },
      { text: `Hello through ${protocol}.` }
    ])

    await test.step(`connect the same API by its public address, with ${protocol}`, async () => {
      const dialog = await open()
      await dialog.getByLabel("Base URL").fill(`${publicAi}/v1`)
      await dialog.getByLabel("API Token").fill("sk-mock-key")
      await browser.locator("[role=dialog] .p-select:has(#model_model_id) .p-select-dropdown").tap()
      await screen.getByRole("option", "mock-second").tap()
      await dialog.getByRole("button", "Advanced options").tap()
      await dialog.getByRole("button", protocol).tap()
      await dialog.getByRole("button", "Test Connection").tap()
      await dialog.getByRole("button", "Connect").tap({ timeout: 60_000 })
      await expect(dialog).toBeHidden()
    })

    await test.step("assign it and get a reply that needs a tool", async () => {
      const [saved] = await connections.list("models")
      const [agent, ...others] = await assistants.list()
      await assistants.save([{ ...agent!, model_rid: saved!.id, model_id: "mock-second" }, ...others])
      await openHome({ app, screen })
      await sendFromHome({ screen }, `Who are you? [${request}]`)
      await expect(screen.getByText(`Hello through ${protocol}.`)).toBeVisible({ timeout: 60_000 })
      const requests = await ai.requests(request)
      expect(requests.map((sent) => [sent.path, sent.model])).toEqual([[path, "mock-second"], [path, "mock-second"]])
      expect(requests[1]!.messages.at(-1)!.content).toContain("from the terminal")
    })
  }
})
