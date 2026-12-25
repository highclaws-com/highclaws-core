import { mkdtempSync, rmSync, writeFileSync } from "node:fs"
import { tmpdir } from "node:os"
import { join } from "node:path"
import { fileURLToPath } from "node:url"

export const TESTS = fileURLToPath(new URL("..", import.meta.url))
export const TEMPLATE = join(TESTS, "../templates/tests.yml")
export const E2E = join(TESTS, "node_modules/.bin/e2e")

const dirs: string[] = []
process.on("exit", () => dirs.forEach((dir) => rmSync(dir, { recursive: true, force: true })))

export function temporaryDir(): string {
  const dir = mkdtempSync(join(tmpdir(), "selftest-"))
  dirs.push(dir)
  return dir
}

export function credentialsFile(text: string): string {
  const file = join(temporaryDir(), "tests.yml")
  writeFileSync(file, text, { mode: 0o600 })
  return file
}
