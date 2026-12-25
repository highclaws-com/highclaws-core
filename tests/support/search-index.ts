import { setTimeout } from "node:timers/promises"
import { defineService } from "e2e"
import { apiFor } from "./api.ts"
import { sandboxExists } from "./assistants.ts"
import { sandboxUrl, token } from "./environment.ts"

export function searchIndexService() {
  return defineService({
    async *start() {
      yield {}

      const api = apiFor(token)
      const search = `${sandboxUrl}/search-api/api/v1`
      if (!await sandboxExists(api)) return
      for (let seconds = 0; seconds < 60; seconds++) {
        await setTimeout(1_000)
        if (!(await api("GET", `${search}/status`)).is_indexing) break
      }
      await api("POST", `${search}/index`)
    }
  })
}
