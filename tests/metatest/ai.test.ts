import assert from "node:assert/strict"
import { describe, test } from "node:test"
import { PROTOCOLS, type Reply } from "../support/mocks/ai-protocols.ts"
import { chooseReply } from "../support/mocks/ai.ts"

const replies = new Map<string, Reply[]>([
  ["t-1", [{ tool: "write_file", arguments: {} }, { text: "Saved." }]],
  ["t-2", [{ text: "Another test's answer." }]]
])
const user = (content: string) => ({ role: "user", content })
const assistant = { role: "assistant", content: "" }
const request = (messages: { role: string; content: string }[], tools = ["write_file"]) =>
  ({ model: "mock-model", messages, tools })
const reply = (...args: Parameters<typeof request>) => chooseReply(replies, request(...args), "mock-1")

describe("the mock AI", () => {
  test("answers each test with its own script, step by step", () => {
    assert.deepEqual(reply([user("Save it [t-1]")]), { tool: "write_file", arguments: {} })
    assert.deepEqual(reply([user("Save it [t-1]"), assistant]), { text: "Saved." })
    assert.deepEqual(reply([user("Hi [t-2]")]), { text: "Another test's answer." })
  })

  test("follows the last message of a longer chat", () => {
    const chat = [user("Save it [t-1]"), assistant, assistant, user("And now? [t-2]")]
    assert.deepEqual(reply(chat), { text: "Another test's answer." })
  })

  test("follows the last ID of a message that quotes earlier ones", () => {
    assert.deepEqual(reply([user("Ann: Save it [t-1]\nBob: Hi [t-2]")]), { text: "Another test's answer." })
  })

  test("reads a conversation with a tool call alike in both protocols", () => {
    const chat = PROTOCOLS["/v1/chat/completions"]!.read({
      model: "mock-model",
      messages: [
        { role: "system", content: "Be kind" },
        { role: "user", content: [{ type: "text", text: "Save it [t-1]" }] },
        { role: "assistant", content: null, tool_calls: [{ id: "call_1" }] },
        { role: "tool", content: "saved" }
      ],
      tools: [{ type: "function", function: { name: "write_file" } }]
    })
    assert.deepEqual(chat, {
      model: "mock-model",
      messages: [
        { role: "system", content: "Be kind" }, user("Save it [t-1]"), assistant, { role: "tool", content: "saved" }
      ],
      tools: ["write_file"]
    })
    assert.deepEqual(PROTOCOLS["/v1/responses"]!.read({
      model: "mock-model",
      instructions: "Be kind",
      input: [
        { role: "user", content: [{ type: "input_text", text: "Save it [t-1]" }] },
        { type: "function_call", call_id: "call_1", name: "write_file", arguments: "{}" },
        { type: "function_call_output", call_id: "call_1", output: "saved" }
      ],
      tools: [{ type: "function", name: "write_file" }]
    }), chat)
  })

  test("names chats so that they can be found again, and answers everything else with OK", () => {
    assert.deepEqual(reply([user("Save it [t-1]")], []), { text: "Chat t-1" })
    assert.deepEqual(reply([user("Hello")], []), { text: "Chat mock-1" })
    assert.deepEqual(reply([user("Hello")]), { text: "OK" })
  })
})
