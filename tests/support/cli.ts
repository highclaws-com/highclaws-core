import { execFile, spawn, type ChildProcess } from "node:child_process"
import { once } from "node:events"
import { existsSync, readdirSync, statSync } from "node:fs"
import { mkdir, mkdtemp, rm, writeFile } from "node:fs/promises"
import { tmpdir } from "node:os"
import { join } from "node:path"
import { createInterface } from "node:readline"
import { fileURLToPath } from "node:url"
import { promisify } from "node:util"
import { domain } from "./environment.ts"

const CLI = fileURLToPath(new URL("../../cli/", import.meta.url))
const DIST = join(CLI, "dist")
const SOURCES = { "hc.js": "src", "hc-proxy": "proxy-helper" }
const execute = promisify(execFile)

export function needsCli(): { skip?: string } {
  const current = Object.entries(SOURCES).every(([program, source]) =>
    existsSync(join(DIST, program)) && readdirSync(join(CLI, source), { recursive: true, encoding: "utf8" })
      .every((file) => statSync(join(CLI, source, file)).mtimeMs < statSync(join(DIST, program)).mtimeMs))
  if (current) {
    return {}
  } else {
    return { skip: "needs a current cli/dist, built by \"npm ci && npm run build:local\" in cli" }
  }
}

interface Hc {
  run(args: string[], input?: string): Promise<string>
  start(args: string[], input?: string): { line: Promise<string>; running: () => boolean }
}

function isRunning(child: ChildProcess): boolean {
  return child.exitCode === null && child.signalCode === null
}

async function firstLine(child: ChildProcess): Promise<string> {
  for await (const line of createInterface({ input: child.stdout! })) return line
  throw new Error("The command ended without output")
}

export async function withHc(use: (hc: Hc) => Promise<void>): Promise<void> {
  const home = await mkdtemp(join(tmpdir(), "hc-"))
  const env = { ...process.env, XDG_CONFIG_HOME: home, XDG_CACHE_HOME: home }
  const started: ChildProcess[] = []
  await mkdir(join(home, "highclaws"))
  await writeFile(join(home, "highclaws", "config.json"), JSON.stringify({ domain }))

  try {
    await use({
      async run(args, input = "") {
        const command = execute("node", [join(DIST, "hc.js"), ...args], { env, timeout: 120_000 })
        command.child.stdin!.end(input)
        const { stdout } = await command
        return stdout.trim()
      },
      start(args, input = "") {
        const child = spawn("node", [join(DIST, "hc.js"), ...args], { env, stdio: ["pipe", "pipe", "ignore"] })
        child.stdin!.end(input)
        started.push(child)
        const line = firstLine(child)
        line.catch(() => {})
        return { line, running: () => isRunning(child) }
      }
    })
  } finally {
    await Promise.all(started.filter(isRunning).map((child) => {
      child.kill()
      return once(child, "exit")
    }))
    await rm(home, { recursive: true })
  }
}
