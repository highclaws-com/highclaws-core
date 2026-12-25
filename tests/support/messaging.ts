import type { WebFixtures } from "@e2e-dev/web"
import { expect, type Screen } from "e2e"
import { asAgent } from "./containers.ts"
import type { Ai } from "./mocks/ai.ts"
import { openHome, sendFromHome } from "./pages/home.ts"

export async function platformState(platform: string): Promise<string> {
  const { platforms } = JSON.parse(await asAgent("cat", "/home/agent/.hermes/gateway_state.json"))
  const { state, error_message } = platforms[platform] ?? { state: "missing" }
  return error_message ? `${state}: ${error_message}` : state
}

export async function webhookState(): Promise<string> {
  const url = "http://127.0.0.1:8646/line/webhook/health"
  return await asAgent("curl", "-s", "-o", "/dev/null", "-w", "%{http_code}", url).catch(() => "not listening")
}

export async function writeToHomeChannel(
  { ai, app, screen }: Pick<WebFixtures, "app"> & { ai: Ai; screen: Screen }, platform: string, text: string, id: string
): Promise<void> {
  await ai.script(`${id}-home`, [
    { tool: "terminal", arguments: { command: `hermes send --to ${platform} "${text}"` } },
    { text: "I wrote to your home channel." }
  ])
  await openHome({ app, screen })
  await sendFromHome({ screen }, `Write "${text}" to my home channel [${id}-home]`)
  await expect(screen.getByText("I wrote to your home channel.")).toBeVisible({ timeout: 60_000 })
}

export async function call(method: string, url: string, authorization: string, body?: object): Promise<any> {
  const response = await fetch(url, {
    method,
    headers: { "content-type": "application/json; charset=utf-8", ...(authorization && { authorization }) },
    body: body && JSON.stringify(body)
  })
  const answer = await response.json()
  if (!response.ok || answer.ok === false || answer.code) {
    throw new Error(`${method} ${url} answered ${response.status}: ${JSON.stringify(answer).slice(0, 500)}`)
  }
  return answer
}
