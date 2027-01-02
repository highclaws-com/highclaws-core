import { randomBytes } from "node:crypto"
import { createOpenAICompatible } from "@ai-sdk/openai-compatible"
import { credential, needs } from "./credentials.ts"

export function needsAgent(): { skip?: string } {
  return needs("test_agent.base_url", "test_agent.model_api_key", "test_agent.model_id")
}

export function agentModel() {
  const session = randomBytes(16).toString("hex")
  return createOpenAICompatible({
    name: "test_agent",
    baseURL: credential("test_agent.base_url"),
    apiKey: credential("test_agent.model_api_key"),
    headers: { "x-opencode-session": session, "CommandCode-Session-Id": session }
  }).chatModel(credential("test_agent.model_id"))
}
