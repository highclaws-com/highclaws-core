import { expect } from "e2e"
import { openHome, sendFromHome } from "../support/pages/home.ts"
import { test } from "../support/test.ts"

test("Customize the Home Page", { tags: ["alone"] }, async ({
  ai, app, browser, files, homePage, id, screen, tasks, worktree
}) => {
  await files.write(`/${worktree}/packing-list.md`, "# Packing list\n")
  const task = await tasks.create({ name: `Reminder ${id}`, schedule: "0 9 * * *", prompt: "Suggest dinner" })
  const card = `
<section role="region" aria-label="Latest result" style="position: fixed; right: 2rem; top: 5rem">No runs yet</section>
<a href="/file-browser/${worktree}/packing-list.md?mode=preview" target="_blank"
  style="position: fixed; right: 2rem; top: 7rem">Open packing list</a>
<script>
  fetch("/event/api/v1/crons/${task.id}/msgs").then((response) => response.json()).then(({ data }) => {
    if (data.length) document.querySelector("section[role=region]").textContent = data.at(-1).payload.context.response
  })
</script>`
  const latest = screen.getByRole("region", "Latest result")
  await ai.script(id, [
    { tool: "terminal", arguments: { command: `cat >> ${homePage}/index.html <<'END'\n${card}\nEND` } },
    { text: "Your page has a new card." }
  ])
  await ai.script(`${id}-2`, [{ text: "Chat still works." }])

  await test.step("ask the assistant for a card", async () => {
    await openHome({ app, screen })
    await sendFromHome({ screen }, `Show my latest reminder on this page [${id}]`)
    await expect(screen.getByText("Your page has a new card.")).toBeVisible()
    await screen.getByRole("button", /Refresh/).tap()
    await expect(latest).toHaveText("No runs yet")
  })

  await test.step("open a file from it", async () => {
    const viewer = await browser.waitForPopup(() => screen.getByRole("link", "Open packing list").tap())
    await expect(screen.getByRole("heading", "Packing list")).toBeVisible()
    await viewer.close()
  })

  await test.step("see the task's latest result on it", async () => {
    await tasks.report(task, { success: true, response: "Soup, pasta or salad." })
    await screen.getByRole("button", /Refresh/).tap()
    await expect(latest).toHaveText("Soup, pasta or salad.")
  })

  await test.step("keep the card in another theme", async () => {
    await screen.getByRole("combobox").first().selectOption("Night")
    await expect(browser.locator("html")).toHaveAttribute("data-theme", "night")
    await expect(latest).toBeVisible()
  })

  await test.step("keep chatting", async () => {
    await sendFromHome({ screen }, `Are you there? [${id}-2]`)
    await expect(screen.getByText("Chat still works.")).toBeVisible()
  })
})
