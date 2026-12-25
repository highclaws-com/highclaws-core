import type { Api } from "./api.ts"
import { sandboxUrl } from "./environment.ts"

export function filesOf(api: Api, url = sandboxUrl) {
  const base = `${url}/file-api/api`

  return {
    async read(path: string): Promise<Buffer> {
      return await api("GET", `${base}/file/content?path=${encodeURIComponent(path)}`)
    },
    async write(path: string, content: string | Buffer): Promise<void> {
      await api("PUT", `${base}/file/content?path=${encodeURIComponent(path)}`, Buffer.from(content))
    },
    async createFolder(dir: string, name: string): Promise<void> {
      await api("POST", `${base}/folders`, { dir, name })
    },
    async remove(path: string): Promise<void> {
      await api("DELETE", `${base}/file?path=${encodeURIComponent(path)}`)
    },
    async names(dir: string): Promise<string[]> {
      const { items } = await api("GET", `${base}/files?dir=${encodeURIComponent(dir)}`)
      return items.map(({ name }: { name: string }) => name)
    }
  }
}

export type Files = ReturnType<typeof filesOf>
