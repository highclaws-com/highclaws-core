import { setTimeout } from "node:timers/promises"
import { defineService } from "e2e"
import { asAgent } from "../containers.ts"
import { address } from "../environment.ts"
import { listen, sendJson, type Yielded } from "./http.ts"

interface Message {
  message_id: number
  date: number
  chat: { id: number; type: "private" | "supergroup" }
  from?: { id: number; is_bot: boolean; first_name: string }
  text: string
  reply_to_message?: Message
}

interface Bot {
  updates: { update_id: number; message: Message }[]
  sent: Message[]
}

const SERVER_SETTING = "platforms.telegram.extra.base_url"

export function telegramService() {
  return defineService({
    async *start() {
      const bots = new Map<string, Bot>()
      let lastId = Math.floor(Date.now() / 1000)

      function botOf(token: string): Bot {
        if (!bots.has(token)) bots.set(token, { updates: [], sent: [] })
        return bots.get(token)!
      }

      const userOf = (token: string) =>
        ({ id: Number(token.split(":")[0]), is_bot: true, first_name: "Test bot", username: "test_bot" })

      function message(chat: number, text: string): Message {
        return {
          message_id: ++lastId,
          date: Math.floor(Date.now() / 1000),
          chat: { id: chat, type: chat < 0 ? "supergroup" : "private" },
          text
        }
      }

      const server = await listen(address, async ({ url, body }, response) => {
        const [, token, method] = url.pathname.match(/^\/bot([^/]+)\/(\w+)$/)!
        const input = new URLSearchParams(body.toString())
        const text = input.get("parse_mode") === "MarkdownV2"
          ? input.get("text")?.replace(/\\(.)/g, "$1") ?? ""
          : input.get("text") ?? ""
        const bot = botOf(token!)
        const answer = (result: unknown) => sendJson(response, { ok: true, result })

        switch (method) {
          case "getMe":
            answer(userOf(token!))
            break
          case "getUpdates":
            bot.updates = bot.updates.filter(({ update_id }) => update_id >= Number(input.get("offset")))
            if (bot.updates.length === 0) await setTimeout(500)
            answer(bot.updates)
            break
          case "sendMessage":
            bot.sent.push(message(Number(input.get("chat_id")), text))
            answer(bot.sent.at(-1))
            break
          case "editMessageText": {
            const edited = bot.sent.find(({ message_id }) => message_id === Number(input.get("message_id")))!
            edited.text = text
            answer(edited)
            break
          }
          default:
            answer(true)
        }
      })

      yield {
        async serve(profile: string) {
          await asAgent("hermes", "-p", profile, "config", "set", SERVER_SETTING, server.url)
        },
        async release(profile: string) {
          await asAgent("hermes", "-p", profile, "config", "unset", SERVER_SETTING)
        },
        async write(token: string, from: number, text: string, { chat = from, reply = false } = {}) {
          const { updates, sent } = botOf(token)
          const last = sent.findLast((message) => message.chat.id === chat)
          updates.push({
            update_id: ++lastId,
            message: {
              ...message(chat, text),
              from: { id: from, is_bot: false, first_name: "Tester" },
              ...(reply && { reply_to_message: { ...last!, from: userOf(token) } })
            }
          })
        },
        async sent(token: string, to: number) {
          return botOf(token).sent.filter(({ chat }) => chat.id === to).map(({ text }) => text)
        }
      }

      await server.close()
    }
  })
}

export type Telegram = Yielded<ReturnType<typeof telegramService>>
