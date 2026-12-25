import { setTimeout } from "node:timers/promises"
import { expect } from "e2e"
import { manage, openTasks, taskRow } from "../support/pages/tasks.ts"
import { test } from "../support/test.ts"

test("Pause, resume, watch and delete a task", { timeout: 300_000 }, async ({
  ai, app, browser, id, screen, tasks
}) => {
  const name = `Minute check ${id}`
  const logs = screen.getByRole("article")
  const runs = async () => (await ai.requests(id)).length
  const watching = async () => (await tasks.list(name))[0]!.watching
  const task = await tasks.create({ name, schedule: "every 1m", prompt: `Check now [${id}]` })
  const report = (response: string) => tasks.report(task, { success: true, response })

  await test.step("pause it, hide it with other stopped tasks and see that it does not run", async () => {
    await openTasks({ app })
    await manage({ browser, screen }, name, "Pause task")
    await expect(taskRow({ screen }, name)).toContainText("Paused")
    await screen.getByRole("switch").tap()
    await expect(taskRow({ screen }, name)).toBeHidden()
    await screen.getByRole("switch").tap()
    await expect(taskRow({ screen }, name)).toBeVisible()
    await setTimeout(new Date(task.next_run_at).getTime() + 70_000 - Date.now())
    expect(await runs()).toBe(0)
  })

  await test.step("resume it without recording its runs and see that it still runs", async () => {
    await report("Soup")
    await manage({ browser, screen }, name, "Unwatch task")
    await expect.poll(watching).toBe(false)
    await manage({ browser, screen }, name, "Resume task")
    await expect(taskRow({ screen }, name)).toContainText("Scheduled")
    await expect.poll(async () => (await tasks.list(name))[0]!.last_run_at, { timeout: 150_000 }).toBeTruthy()
    expect(await runs()).toBeGreaterThan(0)
  })

  await test.step("find it scheduled again, with only its earlier log", async () => {
    await openTasks({ app })
    await expect(taskRow({ screen }, name)).toContainText("Scheduled")
    await screen.getByRole("button", name).tap()
    await expect(logs).toHaveText([/Soup/])
    await browser.keyboard.press("Escape")
  })

  await test.step("record its runs again", async () => {
    await manage({ browser, screen }, name, "Watch task")
    await expect.poll(watching).toBe(true)
    await report("Salad")
    await screen.getByRole("button", name).tap()
    await expect(logs).toHaveText([/Soup/, /Salad/])
    await browser.keyboard.press("Escape")
  })

  await test.step("delete it", async () => {
    await manage({ browser, screen }, name, "Delete task")
    await screen.getByRole("alertdialog").getByRole("button", "Delete task").tap()
    await expect(taskRow({ screen }, name)).toBeHidden()
    expect(await tasks.list(name)).toEqual([])
  })
})
