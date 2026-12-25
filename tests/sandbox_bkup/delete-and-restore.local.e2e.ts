import { randomBytes } from "node:crypto"
import { afterAll, describe, expect } from "e2e"
import { apiFor, type Api } from "../support/api.ts"
import { assistantsOf } from "../support/assistants.ts"
import { connectionsOf } from "../support/connections.ts"
import { central, docker, sandboxContainer } from "../support/containers.ts"
import { domain, nodeId, sandboxUrl, token } from "../support/environment.ts"
import { filesOf } from "../support/files.ts"
import type { Website } from "../support/mocks/website.ts"
import { backUpFiles, keptBackup, takeSnapshot } from "../support/pages/backups.ts"
import { confirm, openConsole, pick, sandboxRow } from "../support/pages/console.ts"
import { openHome, sendFromHome } from "../support/pages/home.ts"
import { tabsOf } from "../support/tabs.ts"
import { tasksOf } from "../support/tasks.ts"
import { test } from "../support/test.ts"

const id = `t-${randomBytes(3).toString("hex")}`
const restored = `r${id}`
const buddy = `Buddy-${id}`
const persona = `You collect recipes ${id}.`
const preference = `Never cooks with onions ${id}`
const skill = `shopping-list-${id}`
const snapshots = ["AI Assistant", "Browser Logins", "Database"]
const place = "Pacific/Chatham"

async function sandboxes(api: Api): Promise<{ provision_id: string; name: string; node_id: string }[]> {
  return (await api("GET", "/provision/api/v1/provisions?show_deleted=false&limit=100")).items
}

async function messagingApps(api: Api, url: string): Promise<string[]> {
  const { items } = await api("GET", `${url}/mgr/api/v1/connectors?profile=default`)
  return items.map(({ provider }: { provider: string }) => provider)
}

async function query(api: Api, node: string, sql: string): Promise<string> {
  const { items } = await api("GET", `https://${node}.${domain}/mgr/api/v1/db`)
  const { username, password, db_host, db_port, db_name } =
    items.find((item: { db_name: string }) => item.db_name === `db_${id}`)
  const address = `postgresql://${username}:${password}@${db_host}:${db_port}/${db_name}`
  return await docker("exec", await sandboxContainer("sandbox_env", node), "psql", address, "-tAc", sql)
}

describe("Delete and restore", { serial: true, tags: ["last"], timeout: 1_500_000 }, () => {
  const deleted: string[] = []
  const clocks = { browser: "", tasks: "" }
  let original = ""

  afterAll(async () => {
    const api = apiFor(token)
    for (const { name, provision_id } of await sandboxes(api)) {
      if (name === restored) await api("DELETE", `/provision/api/v1/provision/${provision_id}`)
    }
    const { items } = await api("GET", "/provision/api/v1/orphan-bkt?include_claimed=false&limit=100")
    for (const { provision_id } of items) {
      if (deleted.includes(provision_id)) await api("DELETE", `/provision/api/v1/orphan-bkt/${provision_id}`)
    }
    for (const { id: rid, name } of await connectionsOf(api).list("connectors")) {
      if (name === id) await connectionsOf(api).remove("connectors", rid)
    }
  })

  test("Back up and delete a sandbox", async ({ ai, api, app, browser, screen, services }) => {
    const website = services.website as Website
    const dialog = screen.getByRole("dialog", "Back Up and Delete")
    const [sandbox] = await sandboxes(api)
    original = sandbox!.name
    deleted.push(sandbox!.provision_id)

    await test.step("fill it with a file, a table, an assistant and a login", async () => {
      await api("POST", `${sandboxUrl}/mgr/api/v1/disk/${id}`)
      await filesOf(api).write(`/${id}/recipe.md`, "Tomato soup")
      await api("POST", `${sandboxUrl}/mgr/api/v1/db/${id}`)
      await query(api, nodeId, "create table books (title text); insert into books values ('Dune')")
      const { id: profile } = await assistantsOf(api).add(buddy)
      const { items } = await api("GET", `${sandboxUrl}/mgr/api/v1/prompt/persona`)
      await api("PUT", `${sandboxUrl}/mgr/api/v1/prompt/persona`, items.map((item: { profile_id: string }) =>
        item.profile_id === profile ? { ...item, prompt: persona } : item))
      await tabsOf(api).open(`${website.url}/${id}/account?sign-in=${id}`)
    })

    await test.step("connect a messaging app", async () => {
      const { id: rid } = await api("POST", "/connectors/api/v1/connectors", {
        name: id, provider: "Line", auth_method: "token",
        key: { channel_access_token: `token-${id}`, channel_secret: `secret-${id}`, allow_all_users: "true" }
      })
      await connectionsOf(api).assign("connectors", { default: [rid] })
      expect(await messagingApps(api, sandboxUrl)).toEqual(["Line"])
    })

    await test.step("have a chat that leaves a memory, a skill and a task", async () => {
      const content = `---\nname: ${skill}\ndescription: Write a shopping list.\n---\n\nSort it by aisle.\n`
      await ai.script(id, [
        { tool: "memory", arguments: { target: "user", operations: [{ action: "add", content: preference }] } },
        { tool: "skill_manage", arguments: { operations: [{ action: "create", name: skill, content }] } },
        {
          tool: "cronjob_manage",
          arguments: { action: "create", name: `Dinner ${id}`, schedule: "0 9 * * *", prompt: "Suggest a dinner" }
        },
        { text: "I know your recipes." }
      ])
      await openHome({ app, screen })
      await sendFromHome({ screen }, `Remember my recipes [${id}]`)
      await expect(screen.getByText("I know your recipes.")).toBeVisible({ timeout: 60_000 })
    })

    await test.step("close the wizard halfway, which changes nothing", async () => {
      await openConsole({ app, browser })
      await pick({ screen }, sandboxRow({ browser }), "Back Up and Delete")
      await dialog.getByRole("button", "Next").tap()
      await dialog.getByRole("button", "Close").tap()
      await expect(dialog).toBeHidden()
      expect(await sandboxes(api)).toHaveLength(1)
    })

    await test.step("take a snapshot of everything", async () => {
      await openConsole({ app, browser })
      await pick({ screen }, sandboxRow({ browser }), "Back Up and Delete")
      for (const step of snapshots) {
        await expect(dialog.getByRole("tab", new RegExp(step))).toBeEnabled()
        await takeSnapshot(dialog)
        await dialog.getByRole("button", "Next").tap()
      }
      await expect(dialog.getByRole("button", "Confirm")).toBeDisabled()
      await backUpFiles(dialog)
    })

    await test.step("delete it and find its backup", async () => {
      await dialog.getByRole("button", "Confirm").tap()
      await expect(screen.getByText("Sandbox deleted.")).toBeVisible({ timeout: 300_000 })
      expect(await sandboxes(api)).toEqual([])
      await expect(await keptBackup({ app, browser, screen }, original)).toContainText("Backed Up")
    })
  })

  test("Restore a sandbox from its backup", async ({ ai, api, app, browser, screen, services }) => {
    const website = services.website as Website
    const row = browser.locator("tr[aria-level='1']").filter({ hasText: restored })

    await test.step("create a sandbox from the backup", async () => {
      const dialog = screen.getByRole("dialog", "Create Sandbox")
      const backup = browser.locator("#create_sandbox_backup")
      const model = browser.locator("#create_sandbox_model")
      await app.open("/console/sandbox")
      await screen.getByRole("button", "Create").tap()
      await backup.tap()
      await screen.getByRole("option", original).first().tap()
      await browser.locator("#create_sandbox_backup .p-select-clear-icon").tap()
      await expect(dialog.getByLabel(/^AI Assistant/)).toBeHidden()
      await expect(model).not.toHaveAttribute("class", /p-disabled/)
      await backup.tap()
      await screen.getByRole("option", original).first().tap()
      for (const kind of snapshots) await expect(dialog.getByLabel(new RegExp(`^${kind}`))).toBeChecked()
      await expect(model).toHaveAttribute("class", /p-disabled/)
      await browser.locator("#create_sandbox_timezone").tap()
      await screen.getByRole("searchbox").fill(place)
      await screen.getByRole("option", place).tap()
      await dialog.getByLabel("Name").fill(restored)
      await dialog.getByRole("button", "Create").tap()
      await expect(dialog).toBeHidden({ timeout: 30_000 })
      await expect(row).toContainText(/Creating|Installing/)
      await expect(async () => {
        await screen.getByRole("button", "Refresh").tap()
        await expect(row).toContainText("Ready", { timeout: 10_000 })
      }).toPass({ timeout: 1_200_000 })
    })

    const { provision_id, node_id } = (await sandboxes(api))[0]!
    const url = `https://${node_id}.${domain}`
    deleted.push(provision_id)

    await test.step("find the file, the table and the login", async () => {
      expect(String(await filesOf(api, url).read(`/${id}/recipe.md`))).toBe("Tomato soup")
      expect(await query(api, node_id, "select title from books")).toBe("Dune")
      await tabsOf(api, url).ready()
      await tabsOf(api, url).open(`${website.url}/${id}/restored`)
      await expect.poll(() => website.cookies(`/${id}/restored`)).toContain(`login=${id}`)
      await expect.poll(() => website.state(`/${id}/restored`)).toBeTruthy()
      clocks.browser = (await website.state(`/${id}/restored`))!.timeZone
    })

    await test.step("find the assistant, its persona, the task and the chat, but no credentials", async () => {
      const agents = await assistantsOf(api, async () => provision_id).list()
      expect(agents.map(({ display_name }) => display_name)).toContain(buddy)
      expect(agents.filter(({ model_rid }) => model_rid !== null)).toEqual([])
      expect(await messagingApps(api, url)).toEqual([])
      const { items } = await api("GET", `${url}/mgr/api/v1/prompt/persona`)
      expect(items.map(({ prompt }: { prompt: string }) => prompt)).toContain(persona)
      expect(await tasksOf(api, url).list(id)).toHaveLength(1)
      clocks.tasks = (await api("GET", `${url}/mgr/api/v1/timezone`)).timezone
      await openHome({ app, screen }, url)
      await screen.getByText(`Chat ${id}`).tap()
      await expect(screen.getByText("I know your recipes.")).toBeVisible()
    })

    await test.step("pick a model again and get a reply that knows the memory and the skill", async () => {
      const dialog = screen.getByRole("dialog", "Configure AI Assistants")
      await ai.script(`${id}-2`, [{ text: "I am back." }])
      await openConsole({ app, browser }, restored)
      await pick({ screen }, sandboxRow({ browser }, restored), "Configure AI Assistants")
      await browser.locator(".agent-card .p-select").first().tap()
      await screen.getByRole("option").filter({ hasText: ai.connection }).tap()
      await dialog.getByRole("button", "Confirm").tap()
      await expect(screen.getByText("AI assistants configured successfully.")).toBeVisible({ timeout: 90_000 })
      await openHome({ app, screen }, url)
      await sendFromHome({ screen }, `Are you there? [${id}-2]`)
      await expect(screen.getByText("I am back.")).toBeVisible({ timeout: 60_000 })
      const instructions = (await ai.requests(`${id}-2`))[0]!.messages[0]!.content
      expect(instructions).toContain(preference)
      expect(instructions).toContain(skill)
    })

    await test.step("find no step for databases in the wizard once there are none", async () => {
      const wizard = screen.getByRole("dialog", "Back Up and Delete")
      const { items } = await api("GET", `${url}/mgr/api/v1/db`)
      for (const { db_name } of items) await api("DELETE", `${url}/mgr/api/v1/db/${db_name.replace("db_", "")}`)
      await openConsole({ app, browser }, restored)
      await pick({ screen }, sandboxRow({ browser }, restored), "Back Up and Delete")
      await expect(wizard.getByRole("tab", /File Backup/)).toBeVisible()
      await expect(wizard.getByRole("tab", /Database/)).toHaveCount(0)
    })

    await test.step("see the backup claimed, so that no other sandbox can use it", async () => {
      await expect(await keptBackup({ app, browser, screen }, original)).toContainText("Claimed")
      const { items } = await api("GET", "/provision/api/v1/orphan-bkt?include_claimed=false&limit=100")
      expect(items.map(({ provision_id }: { provision_id: string }) => provision_id)).not.toContain(deleted[0])
    })
  })

  test("Lose the sandbox but not its backup when the trial ends", async ({ api, app, browser, screen }) => {
    const setTrial = (...options: string[]) => central("billing", "python", "test.py", "--uid", "2", ...options)
    try {
      await test.step("see a warning", async () => {
        await setTrial("--set-trial-remaining", "110")
        await app.open("/console/sandbox")
        await expect(screen.getByText(/^Your trial ends in (2 minutes|a minute)\.$/)).toBeVisible()
      })

      await test.step("wait until the sandbox is deleted", async () => {
        await expect.poll(async () => (await sandboxes(api)).length, { timeout: 600_000 }).toBe(0)
        await browser.reload()
        await expect(screen.getByText(/^Your trial has ended\. File backups are kept for one month/)).toBeVisible()
      })
    } finally {
      await setTrial("--reset-trial-usage")
    }
  })

  test("Delete a kept backup", async ({ app, browser, screen }) => {
    const backup = await keptBackup({ app, browser, screen }, restored)
    await expect(backup).toContainText("Backed Up")
    await pick({ screen }, backup, "Delete")
    await confirm({ screen }, "Delete")
    await expect(screen.getByText("Backup storage deleted.")).toBeVisible({ timeout: 120_000 })
    await expect(backup).toBeHidden()
  })

  test("Pick a timezone for a restored sandbox", async () => {
    expect(clocks).toEqual({ browser: place, tasks: place })
  })
})
