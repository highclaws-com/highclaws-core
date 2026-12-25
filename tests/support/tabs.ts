import { setTimeout } from "node:timers/promises"
import type { Api } from "./api.ts"
import { asAgent } from "./containers.ts"
import { sandboxUrl } from "./environment.ts"

interface Tab {
  id: string
  title: string
  url: string
  visible: boolean
}

export function tabsOf(api: Api, url = sandboxUrl) {
  const browser = `${url}/web-browser/api`
  const sessions = new Set<string>()

  return {
    async list(part = ""): Promise<Tab[]> {
      const tabs: Tab[] = await api("GET", `${browser}/tabs`)
      return tabs.filter(({ url }) => url.includes(part))
    },
    async ready(): Promise<void> {
      for (let seconds = 0; seconds < 60; seconds++) {
        const tabs = await this.list().catch(() => [])
        if (tabs.length > 0) return
        await setTimeout(1_000)
      }
      throw new Error("The shared browser did not answer in 60 seconds")
    },
    async open(url: string): Promise<string> {
      const { id } = await api("POST", `${browser}/new-tab`, { url, colorScheme: "light", language: "en-US" })
      return id
    },
    browse(session: string, command: string) {
      sessions.add(session)
      return { tool: "terminal", arguments: { command: `agent-browser --session ${session} --pin-tab ${command}` } }
    },
    async close(part: string): Promise<void> {
      for (const { id } of await this.list(part)) await api("POST", `${browser}/close-tab/${id}`)
      for (const session of sessions) {
        await asAgent("sh", "-c", `agent-browser --session ${session} close; rm -f ~/.agent-browser/${session}.*`)
      }
    }
  }
}

export type Tabs = ReturnType<typeof tabsOf>
