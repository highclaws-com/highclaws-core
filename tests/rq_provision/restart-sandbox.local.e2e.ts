import { expect } from "e2e"
import { assistantProcess } from "../support/assistants.ts"
import { asAgent, inSandbox } from "../support/containers.ts"
import { confirm, openConsole, pick, sandboxRow } from "../support/pages/console.ts"
import { openHome, sendFromHome } from "../support/pages/home.ts"
import { test } from "../support/test.ts"

test("Restart the assistants but not the browser", { tags: ["alone"], timeout: 240_000 }, async ({
  ai, app, browser, id, screen, tabs, website
}) => {
  const databaseStart = () => inSandbox("db", "psql", "-U", "postgres", "-Atc", "select pg_postmaster_start_time()")
  const before = await assistantProcess()
  const databaseBefore = await databaseStart()
  const tab = await tabs.open(`${website.url}/${id}/red`)
  const supervisor = "supervisorctl -c /etc/supervisor/user-supervisord.conf"
  const service = `/home/agent/.supervisor/conf.d/${id}.conf`
  const site = () => asAgent("curl", "-s", "-o", "/dev/null", "-w", "%{http_code}", "http://127.0.0.1:8075/")
    .catch(() => "not running")
  await ai.script(id, [{ text: "I am back." }])
  await ai.script(`${id}-2`, [
    { tool: "terminal", arguments: { command: `printf '[program:${id}]\\ncommand=python3 -m http.server 8075\\n' \\
      > ${service} && ${supervisor} update` } },
    { text: "Your website is running." }
  ])

  try {
    await test.step("ask the assistant for a website that keeps running", async () => {
      await openHome({ app, screen })
      await sendFromHome({ screen }, `Keep my website running across restarts [${id}-2]`)
      await expect(screen.getByText("Your website is running.")).toBeVisible({ timeout: 60_000 })
      await expect.poll(site).toBe("200")
    })

    await test.step("restart without force", async () => {
      await openConsole({ app, browser })
      await pick({ screen }, sandboxRow({ browser }), "Restart Sandbox")
      await expect(screen.getByRole("checkbox", "Force restart")).not.toBeChecked()
      await confirm({ screen }, "Restart Sandbox")
      await expect(screen.getByText("Sandbox reload completed.")).toBeVisible({ timeout: 150_000 })
      await assistantProcess(before)
      await browser.reload()
      await expect(sandboxRow({ browser })).toContainText("Ready")
    })

    await test.step("find the browser tab still open and the databases still running", async () => {
      expect((await tabs.list(`/${id}/`)).map((open) => open.id)).toEqual([tab])
      expect(await databaseStart()).toBe(databaseBefore)
    })

    await test.step("find the website running again", async () => {
      await expect.poll(site, { timeout: 60_000 }).toBe("200")
    })

    await test.step("get a reply again", async () => {
      await openHome({ app, screen })
      await sendFromHome({ screen }, `Are you there? [${id}]`)
      await expect(screen.getByText("I am back.")).toBeVisible({ timeout: 60_000 })
    })
  } finally {
    await asAgent("sh", "-c", `rm -f ${service} && ${supervisor} update`)
  }
})
