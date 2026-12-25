import { finished, type Api } from "./api.ts"
import { assistantsOf, provisionId } from "./assistants.ts"

const TABLES = { connectors: "Connectors", passwords: "Passwords" }

type Kind = keyof typeof TABLES
type SavedKind = Kind | "models"
type Assigned = Record<string, number[]>

export interface Connection {
  id: number
  name: string
  provider: string
}

export function connectionsOf(api: Api) {
  return {
    async list(kind: SavedKind): Promise<Connection[]> {
      return (await api("GET", `/connectors/api/v1/${kind}`)).items
    },
    async assigned(kind: Kind): Promise<Assigned> {
      const provision = await provisionId(api)
      const agents = await assistantsOf(api).list()
      return Object.fromEntries(await Promise.all(agents.map(async ({ id }) => {
        const query = new URLSearchParams({ table: TABLES[kind], profile_id: id! })
        return [id, (await api("GET", `/provision/api/v1/sandbox/reload/${provision}?${query}`)).rids]
      })))
    },
    async assign(kind: Kind, wanted: Assigned): Promise<void> {
      const agents = await assistantsOf(api).list()
      const { reload_job_id } = await api(
        "PUT",
        `/provision/api/v1/sandbox/${kind}/${await provisionId(api)}`,
        agents.map(({ id }) => ({ profile_id: id, rids: wanted[id!] ?? [] }))
      )
      await finished(api, reload_job_id)
    },
    async nameNewest(kind: Kind, name: string): Promise<void> {
      const [newest] = await this.list(kind)
      await api("PATCH", `/connectors/api/v1/rename/${kind}/${newest!.id}/name`, { name })
    },
    async remove(kind: SavedKind, id: number): Promise<void> {
      await api("DELETE", `/connectors/api/v1/${kind}/${id}`)
    }
  }
}

export type Connections = ReturnType<typeof connectionsOf>

export async function restoringConnections(api: Api, use: (connections: Connections) => Promise<void>): Promise<void> {
  const connections = connectionsOf(api)
  const kinds = Object.keys(TABLES) as Kind[]
  const models = (await connections.list("models")).map(({ id }) => id)
  const before = await Promise.all(kinds.map(async (kind) =>
    ({ kind, ids: (await connections.list(kind)).map(({ id }) => id), assigned: await connections.assigned(kind) })))
  for (const { kind, assigned } of before) {
    if (Object.values(assigned).flat().length > 0) await connections.assign(kind, {})
  }
  await use(connections)
  for (const { kind, ids, assigned } of before) {
    const added = (await connections.list(kind)).filter(({ id }) => !ids.includes(id))
    if (JSON.stringify(await connections.assigned(kind)) !== JSON.stringify(assigned)) {
      await connections.assign(kind, assigned)
    }
    for (const { id } of added) await connections.remove(kind, id)
  }
  for (const { id } of await connections.list("models")) {
    if (!models.includes(id)) await connections.remove("models", id)
  }
}
