import { existsSync, readFileSync } from "node:fs"
import { fileURLToPath } from "node:url"
import { parse } from "yaml"

const TEMPLATE = fileURLToPath(new URL("../../templates/tests.yml", import.meta.url))
const FILE = process.env.TEST_CREDENTIALS_FILE
  ?? fileURLToPath(new URL("../../secrets/tests.yml", import.meta.url))

function flatten(node: unknown, path: string[] = []): [string, string][] {
  if (node !== null && typeof node === "object") {
    return Object.entries(node).flatMap(([key, child]) => flatten(child, [...path, key]))
  } else {
    return [[path.join("."), String(node ?? "")]]
  }
}

function read(file: string): Map<string, string> {
  return new Map(flatten(parse(readFileSync(file, "utf8"), { intAsBigInt: true })))
}

const names = [...read(TEMPLATE).keys()]

function known(name: string): string {
  if (!names.includes(name)) throw new Error(`${name} is not an entry of ${TEMPLATE}`)
  return name
}

export const credentials = new Map(
  existsSync(FILE)
    ? [...read(FILE)].filter(([name, text]) => text !== "" && !/^<.*>$/.test(text) && known(name))
    : []
)

const PUBLIC = [
  "base_url", "channel_id", "chat_id", "domain", "hostname", "imap_host", "imap_user", "mail_domain", "model_id",
  "username"
]

export const secretValues = Object.fromEntries(
  [...credentials].filter(([name]) => !PUBLIC.includes(name.split(".").at(-1)!))
)

export function credential(name: string): string {
  const text = credentials.get(known(name))
  if (text === undefined) throw new Error(`${name} is not set in secrets/tests.yml`)
  return text
}

export function needs(...wanted: string[]): { skip?: string } {
  const missing = wanted.filter((name) => !credentials.has(known(name)))
  if (missing.length > 0) {
    return { skip: `needs ${missing.join(", ")} in secrets/tests.yml` }
  } else {
    return {}
  }
}

if (import.meta.main) {
  const width = Math.max(...names.map((name) => name.length))
  for (const name of names) {
    console.log(`${name.padEnd(width)}  ${credentials.has(name) ? "set" : "missing"}`)
  }
}
