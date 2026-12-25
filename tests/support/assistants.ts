import { setTimeout } from "node:timers/promises"
import { finished, type Api } from "./api.ts"
import { asAgent } from "./containers.ts"
import { nodeId } from "./environment.ts"

export interface Assistant {
  id: string | null
  display_name: string | null
  model_rid: number | null
  model_id?: string | null
}

export async function ownSandbox(api: Api): Promise<{ provision_id: string; name: string }> {
  const { items } = await api("GET", "/provision/api/v1/provisions?limit=100")
  const sandbox = items.find((item: { node_id: string }) => item.node_id === nodeId)
  if (!sandbox) throw new Error(`The test account has no sandbox ${nodeId}`)
  return sandbox
}

export async function provisionId(api: Api): Promise<string> {
  return (await ownSandbox(api)).provision_id
}

export async function sandboxExists(api: Api): Promise<boolean> {
  return await ownSandbox(api).then(() => true, () => false)
}

export const ASSISTANT_KEY = { authorization: "Bearer hermes-api-server-key" }

export function assistantsOf(api: Api, provision = () => provisionId(api)) {
  return {
    async list(): Promise<Assistant[]> {
      const { agents } = await api("GET", `/provision/api/v1/sandbox/agents/${await provision()}`)
      return agents.map(({ model, ...agent }: Assistant & { model: { model_id: string } | null }) =>
        ({ ...agent, model_id: model?.model_id }))
    },
    async save(agents: Assistant[]): Promise<void> {
      const { reload_job_id } = await api(
        "PUT", `/provision/api/v1/sandbox/agents/${await provision()}`, { agents }
      )
      await finished(api, reload_job_id)
    },
    async add(display_name: string): Promise<Assistant> {
      const before = await this.list()
      await this.save([...before, { ...before[0]!, id: null, display_name }])
      return (await this.list()).find((agent) => agent.display_name === display_name)!
    }
  }
}

export type Assistants = ReturnType<typeof assistantsOf>

export async function assistantProcess(previous = ""): Promise<string> {
  for (let seconds = 0; seconds < 120; seconds++) {
    const answers = await asAgent("curl", "-sf", "http://127.0.0.1:8642/health").then(() => true, () => false)
    const process = await asAgent("cat", "/home/agent/.hermes/gateway.pid").catch(() => previous)
    if (answers && process !== previous) return process
    await setTimeout(1_000)
  }
  throw new Error("The assistant did not start in 120 seconds")
}
