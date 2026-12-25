import { defineService } from "e2e"
import { apiFor } from "../api.ts"
import { assistantsOf, sandboxExists } from "../assistants.ts"
import { removeChats } from "../chats.ts"
import { address, sandboxUrl, token } from "../environment.ts"
import { PROTOCOLS, type AiRequest, type Reply } from "./ai-protocols.ts"
import { listen, sendJson, type Yielded } from "./http.ts"

const MODEL_IDS = ["mock-model", "mock-second"]

function lastMessage({ messages }: AiRequest) {
  const index = messages.findLastIndex(({ role }) => role === "user")
  const ids = messages[index]?.content.matchAll(/\[(t-[\w-]+)\]/g) ?? []
  return { index, id: [...ids].at(-1)?.[1] }
}

export function chooseReply(replies: Map<string, Reply[]>, request: AiRequest, mock: string): Reply {
  const { messages, tools } = request
  const { index, id } = lastMessage(request)
  const round = messages.slice(index).filter(({ role }) => role === "assistant").length
  if (tools.length === 0) {
    return { text: `Chat ${id ?? mock}` }
  } else {
    return replies.get(id ?? "")?.[round] ?? { text: "OK" }
  }
}

export function aiService() {
  return defineService({
    startupTimeout: 180_000,
    shutdownTimeout: 180_000,
    async *start() {
      const name = `mock-${Date.now()}`
      const replies = new Map<string, Reply[]>()
      const requests: (AiRequest & { path: string })[] = []

      const server = await listen(address, async ({ url, body }, response) => {
        const protocol = PROTOCOLS[url.pathname]
        const input = protocol && JSON.parse(body.toString())
        if (url.pathname === "/v1/models") {
          sendJson(response, { object: "list", data: MODEL_IDS.map((id) => ({ id, object: "model" })) })
        } else if (!protocol) {
          sendJson(response, { error: { message: `The mock has no ${url.pathname}` } }, 404)
        } else if (!MODEL_IDS.includes(input.model)) {
          sendJson(response, { error: { message: `The mock has no model ${input.model}` } }, 404)
        } else {
          const request = { ...protocol.read(input), path: url.pathname }
          requests.push(request)
          await protocol.write(response, input, requests.length, chooseReply(replies, request, name))
        }
      })

      const api = apiFor(token)
      const assistants = assistantsOf(api)
      const before = await assistants.list()
      const { id: model_rid } = await api("POST", "/connectors/api/v1/models", {
        name,
        provider: "custom-openai",
        custom_base_url: `${server.url}/v1`,
        model_id: MODEL_IDS[0],
        key: { key: "sk-mock-key" }
      })

      try {
        await assistants.save(before.map((agent) =>
          agent.id === "default" ? { ...agent, display_name: null, model_rid, model_id: MODEL_IDS[0] } : agent))

        yield {
          url: server.url,
          connection: name,
          async script(id: string, steps: Reply[]) {
            replies.set(id, steps)
          },
          async requests(id: string) {
            return requests.filter((request) => request.tools.length > 0 && lastMessage(request).id === id)
          }
        }
      } finally {
        const exists = await sandboxExists(api)
        if (exists) await assistants.save(before)
        await api("DELETE", `/connectors/api/v1/models/${model_rid}`)
        await server.close()
        if (exists) {
          await removeChats(sandboxUrl, [...new Set(requests.map((request) => lastMessage(request).id ?? name))])
        }
      }
    }
  })
}

export type Ai = Yielded<ReturnType<typeof aiService>>
