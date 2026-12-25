import { expect } from "e2e"
import { ownSandbox } from "../support/assistants.ts"
import { sandboxUrl } from "../support/environment.ts"
import { connectionRow, renameConnection } from "../support/pages/connections.ts"
import { confirm, itemRow, openConsole, pick, sandboxRow } from "../support/pages/console.ts"
import { openHome, sendFromHome } from "../support/pages/home.ts"
import { test } from "../support/test.ts"

test("Manage saved models", { tags: ["alone"] }, async ({
  ai, api, app, connections, assistants, browser, files, id, screen, worktree
}) => {
  const { id: model_rid } = await api("POST", "/connectors/api/v1/models", {
    name: `old-${id}`,
    provider: "custom-openai",
    custom_base_url: `${ai.url}/v1`,
    model_id: "mock-second",
    key: { key: `sk-${id}` }
  })
  const [agent, ...others] = await assistants.list()
  const own = { ...agent!, model_rid, model_id: "mock-second" }
  await assistants.save([own, ...others, { ...own, id: null, display_name: `Buddy-${id}` }])
  await ai.script(id, [{ text: "I still answer." }])
  await ai.script(`${id}-2`, [{ text: "I should not answer." }])

  await test.step("rename a connection", async () => {
    await app.open("/console/connectors?tab=Models")
    await renameConnection({ browser, screen }, `old-${id}`, `new-${id}`)
    await expect(connectionRow({ screen }, `new-${id}`)).toContainText((await ownSandbox(api)).name)
  })

  await test.step("delete it while an assistant uses it", async () => {
    await pick({ screen }, connectionRow({ screen }, `new-${id}`), "Delete")
    await confirm({ screen }, "Delete Model")
    await expect(connectionRow({ screen }, `new-${id}`)).toBeHidden()
    await openHome({ app, screen })
    await sendFromHome({ screen }, `Are you there? [${id}]`)
    await expect(screen.getByText("I still answer.")).toBeVisible()
  })

  await test.step("keep all models after a second thought, then disconnect them", async () => {
    const assigned = async () => (await assistants.list()).map(({ model_rid }) => model_rid)
    const before = await assigned()
    await openConsole({ app, browser })
    await pick({ screen }, itemRow({ browser }, "AI Assistant"), "Disconnect All")
    await screen.getByRole("dialog", "Disconnect All").getByRole("button", "Cancel").tap()
    expect(await assigned()).toEqual(before)
    await pick({ screen }, itemRow({ browser }, "AI Assistant"), "Disconnect All")
    await confirm({ screen }, "Disconnect All")
    await expect(itemRow({ browser }, "AI Assistant")).toBeHidden({ timeout: 60_000 })
    expect(await assigned()).toEqual(before.map(() => null))
  })

  await test.step("read in a chat that no model is set up", async () => {
    const lesson = `lesson [${id}-2].md`
    await files.write(`/${worktree}/${lesson}`, "# Say hello\n")
    await app.open(`${sandboxUrl}/file-browser/${worktree}/${encodeURIComponent(lesson)}?context=tutorial&mode=preview`)
    await screen.getByRole("button", "Send to AI").tap()
    await expect(screen.getByText("The AI model is not set up or is temporarily unavailable."))
      .toBeVisible({ timeout: 60_000 })
    expect(await ai.requests(`${id}-2`)).toEqual([])
  })

  await test.step("follow the link to the settings without any saved model", async () => {
    const dialog = screen.getByRole("dialog", "Configure AI Assistants")
    for (const list of ["models", "free_models"]) {
      await browser.route(new RegExp(`/connectors/api/v1/${list}(\\?|$)`), (route) =>
        route.fulfill({ json: { items: [], total_records: 0 } }))
    }
    await openConsole({ app, browser })
    await pick({ screen }, sandboxRow({ browser }), "Configure AI Assistants")
    await expect(dialog).toContainText("No AI models connected yet.")
    await dialog.getByRole("link", "Go to Model settings").tap()
    await expect(browser).toHaveURL(/\/connectors\?tab=Models/)
  })
})
