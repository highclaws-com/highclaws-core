import { expect } from "e2e"
import { asAgent } from "../support/containers.ts"
import { openHome, sendFromHome } from "../support/pages/home.ts"
import { openTasks, taskRow } from "../support/pages/tasks.ts"
import { test } from "../support/test.ts"

test("Schedule a repeating task", async ({ ai, app, browser, id, screen, tasks }) => {
  const name = `Weekend ideas ${id}`
  const script = `/home/agent/.hermes/scripts/${id}.sh`
  await ai.script(id, [
    {
      tool: "cronjob_manage",
      arguments: { action: "create", name, schedule: "0 9 * * 6", prompt: "Suggest something" }
    },
    { text: "Every Saturday at nine." }
  ])

  await test.step("ask the assistant for a weekly task", async () => {
    await openHome({ app, screen })
    await sendFromHome({ screen }, `Send me ideas every Saturday at 9 [${id}]`)
    await expect(screen.getByText("Every Saturday at nine.")).toBeVisible()
  })

  const task = await test.step("read its schedule and next run", async () => {
    await openTasks({ app })
    await expect(taskRow({ screen }, name)).toContainText(/in .* At 09:00, only on Saturday.*Scheduled/)
    const [task] = await tasks.list(name)
    expect(new Date(task!.next_run_at).getTime()).toBeGreaterThan(Date.now())
    return task!
  })

  try {
    await test.step("ask for another time and a script that runs first", async () => {
      await ai.script(`${id}-2`, [
        { tool: "terminal", arguments: { command: `mkdir -p ~/.hermes/scripts && echo date > ${script}` } },
        {
          tool: "cronjob_manage",
          arguments: { action: "update", job_id: task.id, schedule: "30 10 * * 6", script: `${id}.sh` }
        },
        { text: "Every Saturday at half past ten." }
      ])
      await openHome({ app, screen })
      await sendFromHome({ screen }, `Look up the date first, and do it at 10:30 [${id}-2]`)
      await expect(screen.getByText("Every Saturday at half past ten.")).toBeVisible()
    })

    await test.step("find both changes in the list", async () => {
      await openTasks({ app })
      await expect(taskRow({ screen }, name)).toContainText("At 10:30, only on Saturday")
      await screen.getByRole("button", name).tap()
      await expect(browser.locator(".trigger-panel")).toHaveText(new RegExp(`^Script\\s*${id}\\.sh$`))
    })
  } finally {
    await asAgent("rm", "-f", script)
  }
})
