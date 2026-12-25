import { execFile } from "node:child_process"
import { setTimeout } from "node:timers/promises"
import { promisify } from "node:util"
import { nodeId } from "./environment.ts"

const run = promisify(execFile)

export async function docker(...args: string[]): Promise<string> {
  const { stdout } = await run("docker", args, { maxBuffer: 64 * 1024 * 1024 })
  return stdout.trim()
}

async function centralContainer(service: string): Promise<string> {
  const ids = await docker("ps", "-q", "--filter", `label=com.docker.swarm.service.name=swarm-1_${service}`)
  if (!ids) throw new Error(`No running container of swarm-1_${service}`)
  return ids.split("\n")[0]!
}

export async function central(service: string, ...command: string[]): Promise<string> {
  return await docker("exec", await centralContainer(service), ...command)
}

export async function sandboxContainer(service: string, node = nodeId): Promise<string> {
  const id = await docker(
    "ps", "-aq",
    "--filter", `label=com.docker.compose.project=${node}`,
    "--filter", `label=com.docker.compose.service=${service}`
  )
  if (!id) throw new Error(`No container of ${service} in ${node}`)
  return id
}

export async function inSandbox(service: string, ...command: string[]): Promise<string> {
  return await docker("exec", await sandboxContainer(service), ...command)
}

export async function asAgent(...command: string[]): Promise<string> {
  return await docker("exec", "-u", "agent", await sandboxContainer("sandbox_env"), ...command)
}

export async function networkSettled(): Promise<void> {
  const container = await docker("ps", "-aq", "--filter", "label=com.docker.compose.service=sandbox_model_proxy")
  if (container) {
    const startedAt = await docker("inspect", "--format", "{{.State.StartedAt}}", container.split("\n")[0]!)
    await setTimeout(Math.max(0, Date.parse(startedAt) + 3_000 - Date.now()))
  }
}
