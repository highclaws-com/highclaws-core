import { expect } from "e2e"
import german from "../../app/ui_console/src/locales/de-DE/translation.json" with { type: "json" }
import { asAgent } from "../support/containers.ts"
import { confirm, create, itemRow, openConsole, pick, sandboxRow } from "../support/pages/console.ts"
import { openHome, sendFromHome } from "../support/pages/home.ts"
import { test } from "../support/test.ts"

test("Create a database and use it", async ({ ai, app, browser, database, id, screen }) => {
  const row = itemRow({ browser }, database)
  const dialog = screen.getByRole("dialog", "Database Details")

  await test.step("create it in the console", async () => {
    await openConsole({ app, browser })
    await pick({ screen }, sandboxRow({ browser }), "Data Space", "Create Database")
    await create({ screen }, "Create Database", database)
    await expect(row).toContainText("0 Tables")
  })

  await test.step("open its connection prompt from its icon", async () => {
    await row.getByText("Database").tap()
    await expect(dialog.getByRole("textbox")).toHaveValue(/^You can connect to a local PostgreSQL database/)
    await dialog.getByRole("button", "Close").tap()
  })

  const prompt = await test.step("open the prompt from the menu and copy it in German", async () => {
    await pick({ screen }, row, "Prompt")
    await dialog.getByRole("combobox").tap()
    await screen.getByRole("option", "Deutsch").tap()
    await dialog.getByRole("button", "Copy").tap()
    const prompt = await browser.evaluate(() => navigator.clipboard.readText())
    expect(prompt.split("\n")[0]).toBe(german.db_info_prompt.split("\n")[0])
    return prompt
  })
  const link = prompt.match(/postgres(?:ql)?:\/\/\S+/)![0]

  await test.step("paste the prompt to the assistant, who adds a table", async () => {
    const query = "create table books (title text); insert into books values ('Dune')"
    await ai.script(id, [
      { tool: "terminal", arguments: { command: `psql "${link}" -c "${query}"` } },
      { text: "Your reading list is ready." }
    ])
    await openHome({ app, screen })
    await sendFromHome({ screen }, `Keep a reading list here [${id}]\n${prompt}`)
    await expect(screen.getByText("Your reading list is ready.")).toBeVisible()
  })

  await test.step("find the table in the console, then delete the database", async () => {
    await openConsole({ app, browser })
    await expect(row).toContainText("1 Tables")
    await expect(row).toContainText("books")
    await pick({ screen }, row, "Delete Database")
    await confirm({ screen }, "Delete Database")
    await expect(row).toBeHidden()
    const answer = await asAgent("psql", link, "-c", "select title from books").catch(({ message }) => message)
    expect(answer).toContain("authentication failed")
  })
})
