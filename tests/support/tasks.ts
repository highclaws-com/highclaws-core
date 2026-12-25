import { apiFor, type Api } from "./api.ts"
import { ASSISTANT_KEY } from "./assistants.ts"
import { sandboxUrl, token } from "./environment.ts"

interface Task {
  id: string
  name: string
  next_run_at: string
  last_run_at: string | null
  watching: boolean
}

export function tasksOf(api: Api, url = sandboxUrl) {
  const assistant = apiFor(token, ASSISTANT_KEY)

  return {
    async create(task: { name: string; schedule: string; prompt: string }): Promise<Task> {
      return (await assistant("POST", `${url}/openai-endpoint/api/jobs`, task)).job
    },
    async list(part: string, profile = "default"): Promise<Task[]> {
      const query = new URLSearchParams({ include_paused: "true", limit: "200", profile })
      const { data } = await api("GET", `${url}/event/api/v1/crons?${query}`)
      return data.filter(({ name }: Task) => name.includes(part))
    },
    async report(task: Task, context: object, profile = "default"): Promise<void> {
      await api("POST", `${url}/event/api/v1/event`, {
        event_type: "job:end",
        profile,
        context: { job_id: task.id, ...context }
      })
    },
    async remove(part: string): Promise<void> {
      for (const { id } of await this.list(part)) await api("DELETE", `${url}/event/api/v1/crons/${id}`)
    }
  }
}

export type Tasks = ReturnType<typeof tasksOf>
