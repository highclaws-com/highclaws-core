import { once } from "node:events"
import { Agent, request, type RequestOptions } from "node:https"
import { buffer } from "node:stream/consumers"
import { setTimeout } from "node:timers/promises"
import { address, siteUrl } from "./environment.ts"

const lookup: RequestOptions["lookup"] = (_host, options, callback) =>
  options.all ? callback(null, [{ address, family: 4 }]) : callback(null, address, 4)

const agent = new Agent({ keepAlive: true, ...(address && { lookup, rejectUnauthorized: false }) })
const BUSY = [429, 502, 503]

interface Sent {
  status: number
  headers: Record<string, string | string[] | undefined>
  body: Buffer
}

interface Options {
  headers?: Record<string, string>
  body?: string | Buffer
  signal?: AbortSignal
}

export async function send(
  method: string, url: string, { headers = {}, body, signal }: Options = {}
): Promise<Sent> {
  for (let attempt = 0; ; attempt++) {
    const sent = request(new URL(url, siteUrl), { method, agent, headers, signal })
    sent.end(body)
    const [response] = await once(sent, "response")
    const reply = { status: response.statusCode, headers: response.headers, body: await buffer(response) }
    if (!BUSY.includes(reply.status) || attempt === 20) return reply
    await setTimeout(500)
  }
}

export function apiFor(token: string, extra: Record<string, string> = {}) {
  return async function api(method: string, url: string, body?: unknown): Promise<any> {
    const raw = Buffer.isBuffer(body)
    const { status, headers, body: answer } = await send(method, url, {
      headers: {
        accept: "application/json",
        cookie: `JWT_Token=${token}`,
        ...extra,
        ...(body !== undefined && { "content-type": raw ? "application/octet-stream" : "application/json" })
      },
      body: raw || body === undefined ? body : JSON.stringify(body)
    })
    if (status >= 400) throw new Error(`${method} ${url} answered ${status}: ${answer.toString().slice(0, 500)}`)
    if (String(headers["content-type"]).includes("json") && !headers["content-disposition"]) {
      return JSON.parse(answer.toString())
    } else {
      return answer
    }
  }
}

export type Api = ReturnType<typeof apiFor>

export async function finished(api: Api, jobId: string, timeout = 120): Promise<void> {
  for (let seconds = 0; seconds < timeout; seconds++) {
    const { status, error_message, error } = await api("GET", `/provision/api/v1/job/${jobId}`)
    if (status === "finished") return
    if (status === "failed") throw new Error(`Job ${jobId} failed: ${error_message ?? error}`)
    await setTimeout(1_000)
  }
  throw new Error(`Job ${jobId} did not finish in ${timeout} seconds`)
}
