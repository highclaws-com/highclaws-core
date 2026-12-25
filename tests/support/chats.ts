import { setTimeout } from "node:timers/promises"
import { apiFor } from "./api.ts"
import { ASSISTANT_KEY } from "./assistants.ts"
import { token } from "./environment.ts"

interface Chat {
  id: string
  title: string | null
  preview: string | null
}

export async function removeChats(sandboxUrl: string, ids: string[]): Promise<void> {
  const api = apiFor(token, ASSISTANT_KEY)
  const sessions = `${sandboxUrl}/openai-endpoint/api/sessions`

  const end = Date.now() + 90_000
  while (Date.now() < end) {
    const chats: Chat[] | undefined = await api("GET", `${sessions}?limit=200`)
      .then(({ data }) => data.filter(({ title, preview }: Chat) =>
        ids.some((id) => `${title} ${preview}`.includes(id))), () => undefined)
    if (chats?.length === 0) return
    for (const { id } of chats ?? []) await api("DELETE", `${sessions}/${id}`).catch(() => {})
    await setTimeout(1_000)
  }
  throw new Error(`Chats of ${ids.join(", ")} are left in ${sandboxUrl}`)
}
