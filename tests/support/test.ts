import { randomBytes } from "node:crypto"
import { test as base } from "@e2e-dev/web"
import { apiFor, type Api } from "./api.ts"
import { assistantsOf, type Assistants } from "./assistants.ts"
import { removeChats } from "./chats.ts"
import { restoringConnections, type Connections } from "./connections.ts"
import { asAgent, inSandbox, networkSettled } from "./containers.ts"
import { domain, sandboxUrl, token } from "./environment.ts"
import { filesOf, type Files } from "./files.ts"
import type { Ai } from "./mocks/ai.ts"
import type { Telegram } from "./mocks/telegram.ts"
import type { Website } from "./mocks/website.ts"
import { tabsOf, type Tabs } from "./tabs.ts"
import { tasksOf, type Tasks } from "./tasks.ts"
import { closeTunnel, openTunnel } from "./tunnel.ts"

export const signedOut = base.extend<{ id: string }>({
  id: async ({}, use) => {
    await use(`t-${randomBytes(3).toString("hex")}`)
  }
})

export const signedIn = signedOut.extend<{ api: Api }>({
  app: async ({ app, browser }, use) => {
    await browser.setCookies([{
      name: "JWT_Token",
      value: token,
      domain: `.${domain}`,
      secure: true,
      httpOnly: true,
      sameSite: "Lax"
    }])
    await use(app)
  },
  api: async ({}, use) => {
    await use(apiFor(token))
  }
})

export const test = signedIn.extend<{
  ai: Ai
  assistants: Assistants
  chats: void
  connections: Connections
  database: string
  files: Files
  homePage: string
  ownBackups: void
  publicAi: string
  tabs: Tabs
  tasks: Tasks
  telegram: Telegram
  website: Website
  worktree: string
}>({
  app: async ({ app }, use) => {
    await use({
      ...app,
      async open(path) {
        await networkSettled()
        await app.open(path)
      }
    })
  },
  ai: async ({ services }, use) => {
    await use(services.ai as Ai)
  },
  assistants: async ({ api }, use) => {
    const assistants = assistantsOf(api)
    const before = await assistants.list()
    await use(assistants)
    if (JSON.stringify(await assistants.list()) !== JSON.stringify(before)) await assistants.save(before)
  },
  chats: async ({ id }, use) => {
    await use()
    await removeChats(sandboxUrl, [id])
  },
  connections: async ({ api }, use) => {
    await restoringConnections(api, use)
  },
  database: async ({ api, id }, use) => {
    await use(id)
    const { items } = await api("GET", `${sandboxUrl}/mgr/api/v1/db`)
    if (items.some(({ db_name }: { db_name: string }) => db_name === `db_${id}`)) {
      await api("DELETE", `${sandboxUrl}/mgr/api/v1/db/${id}`)
    }
  },
  files: async ({ api }, use) => {
    await use(filesOf(api))
  },
  homePage: async ({ id, worktree }, use) => {
    const copy = `/worktrees/${worktree}/home-ui-default`
    const service = "/home/agent/.supervisor/conf.d/home-ui-default.conf"
    const update = "supervisorctl -c /etc/supervisor/user-supervisord.conf update home-ui-default" +
      " && curl -s -o /dev/null --retry 5 --retry-connrefused http://127.0.0.1:8089/"
    await asAgent("cp", "-r", "/home/agent/home-ui-default", copy)
    await asAgent("cp", service, `/tmp/${id}`)
    await asAgent("sh", "-c", `sed -i 's|^directory=.*|directory=${copy}|' ${service} && ${update}`)
    await use(`${copy}/dist`)
    await asAgent("sh", "-c", `mv /tmp/${id} ${service} && ${update}`)
  },
  ownBackups: async ({ id }, use) => {
    const links = `/worktrees/.${id}`
    const link = (from: string, to: string) => inSandbox(
      "sandbox_env", "find", from, "-maxdepth", "1", "-name", "*.bkup.*.zip", "-exec", "ln", "-t", to, "{}", ";"
    )
    await inSandbox("sandbox_env", "mkdir", links)
    await link("/worktrees", links)
    await use()
    await link(links, "/worktrees")
    await inSandbox("sandbox_env", "rm", "-r", links)
  },
  publicAi: async ({ ai, id }, use) => {
    await use(await openTunnel(ai.url, id))
    await closeTunnel(ai.url)
  },
  tabs: async ({ api }, use) => {
    await use(tabsOf(api))
  },
  tasks: async ({ api, id }, use) => {
    const tasks = tasksOf(api)
    await use(tasks)
    await tasks.remove(id)
  },
  telegram: async ({ connections, services }, use) => {
    const telegram = services.telegram as Telegram
    await telegram.serve("default")
    await use(telegram)
    await telegram.release("default")
  },
  website: async ({ id, services, tabs }, use) => {
    await use(services.website as Website)
    await tabs.close(`/${id}/`)
  },
  worktree: async ({ api, id }, use) => {
    await api("POST", `${sandboxUrl}/mgr/api/v1/disk/${id}`)
    await use(id)
    await api("DELETE", `${sandboxUrl}/mgr/api/v1/disk/${id}`)
  }
})
