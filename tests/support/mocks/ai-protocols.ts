import type { ServerResponse } from "node:http"
import { setTimeout } from "node:timers/promises"
import { sendJson } from "./http.ts"

export type Reply = { text: string; pauseMs?: number } | { tool: string; arguments: object }

export interface AiRequest {
  model: string
  messages: { role: string; content: string }[]
  tools: string[]
}

interface Protocol {
  read(input: any): AiRequest
  write(response: ServerResponse, input: any, number: number, reply: Reply): Promise<void>
}

function plainText(content: unknown): string {
  if (Array.isArray(content)) {
    return content.map((part) => part.text ?? `[${part.type}]`).join("\n")
  } else {
    return String(content ?? "")
  }
}

function send(response: ServerResponse, data: object | string): void {
  if (!response.headersSent) response.writeHead(200, { "content-type": "text/event-stream" })
  if (!response.destroyed) response.write(`data: ${typeof data === "string" ? data : JSON.stringify(data)}\n\n`)
}

async function sendWords(response: ServerResponse, reply: Reply, event: (word: string) => object): Promise<void> {
  const words = "text" in reply ? reply.text.split(/(?<=\s)/) : []
  for (const word of words) {
    if (response.destroyed) return
    send(response, event(word))
    if ("pauseMs" in reply) await setTimeout(reply.pauseMs)
  }
}

const chatCompletions: Protocol = {
  read({ model, messages, tools = [] }) {
    return {
      model,
      messages: messages.map(({ role, content }: any) => ({ role, content: plainText(content) })),
      tools: tools.map((tool: any) => tool.function.name)
    }
  },
  async write(response, { model, stream }, number, reply) {
    const base = { id: `chatcmpl-${number}`, created: Math.floor(Date.now() / 1000), model }
    const usage = { prompt_tokens: 100, completion_tokens: 20, total_tokens: 120 }
    const calls = "tool" in reply
      ? [{
          index: 0,
          id: `call_${number}`,
          type: "function",
          function: { name: reply.tool, arguments: JSON.stringify(reply.arguments) }
        }]
      : undefined
    const finish = calls ? "tool_calls" : "stop"

    if (stream) {
      const chunk = (delta: object, finish_reason: string | null = null) =>
        ({ ...base, object: "chat.completion.chunk", choices: [{ index: 0, delta, finish_reason }] })
      send(response, chunk({ role: "assistant", content: "", tool_calls: calls }))
      await sendWords(response, reply, (content) => chunk({ content }))
      send(response, chunk({}, finish))
      send(response, { ...base, object: "chat.completion.chunk", choices: [], usage })
      send(response, "[DONE]")
      response.end()
    } else {
      const message = { role: "assistant", content: "text" in reply ? reply.text : null, tool_calls: calls }
      const choices = [{ index: 0, message, finish_reason: finish }]
      sendJson(response, { ...base, object: "chat.completion", choices, usage })
    }
  }
}

const responses: Protocol = {
  read({ model, instructions, input, tools = [] }) {
    const items = typeof input === "string" ? [{ role: "user", content: input }] : input
    return {
      model,
      messages: [
        { role: "system", content: plainText(instructions) },
        ...items.map(({ role, type, content, output }: any) => ({
          role: role ?? (type === "function_call_output" ? "tool" : "assistant"),
          content: plainText(content ?? output)
        }))
      ],
      tools: tools.map(({ name }: any) => name)
    }
  },
  async write(response, { model, stream }, number, reply) {
    const item = "tool" in reply
      ? {
          id: `fc_${number}`,
          type: "function_call",
          status: "completed",
          call_id: `call_${number}`,
          name: reply.tool,
          arguments: JSON.stringify(reply.arguments)
        }
      : {
          id: `msg_${number}`,
          type: "message",
          status: "completed",
          role: "assistant",
          content: [{ type: "output_text", text: reply.text, annotations: [] }]
        }
    const answer = {
      id: `resp_${number}`,
      object: "response",
      created_at: Math.floor(Date.now() / 1000),
      status: "completed",
      model,
      output: [item],
      usage: {
        input_tokens: 100,
        input_tokens_details: { cached_tokens: 0 },
        output_tokens: 20,
        output_tokens_details: { reasoning_tokens: 0 },
        total_tokens: 120
      }
    }

    if (stream) {
      const place = { output_index: 0, item_id: item.id }
      const started = { ...item, status: "in_progress", ...("content" in item && { content: [] }) }
      send(response, { type: "response.created", response: { ...answer, status: "in_progress", output: [] } })
      send(response, { type: "response.output_item.added", ...place, item: started })
      await sendWords(response, reply, (delta) =>
        ({ type: "response.output_text.delta", ...place, content_index: 0, delta }))
      send(response, { type: "response.output_item.done", ...place, item })
      send(response, { type: "response.completed", response: answer })
      response.end()
    } else {
      sendJson(response, answer)
    }
  }
}

export const PROTOCOLS: Record<string, Protocol> = {
  "/v1/chat/completions": chatCompletions,
  "/v1/responses": responses
}
