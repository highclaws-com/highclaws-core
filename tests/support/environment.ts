import { readFileSync } from "node:fs"
import { credential, credentials } from "./credentials.ts"

export interface Account {
  email: string
  password: string
  token: string
}

function savedAccount(): Account | undefined {
  const text = process.env.TEST_ACCOUNT_FILE && readFileSync(process.env.TEST_ACCOUNT_FILE, "utf8")
  return text ? JSON.parse(text) : undefined
}

function uidOf(token: string): string {
  return String(JSON.parse(Buffer.from(token.split(".")[1]!, "base64url").toString()).uid)
}

function tokenForUid(uid: string): string | undefined {
  const code = credentials.get("online.login_code")
  if (code && uidOf(code) !== uid) {
    throw new Error(`online.login_code in secrets/tests.yml belongs to uid ${uidOf(code)}, not to uid ${uid}`)
  }
  return code
}

export const local = process.env.TEST_MODE !== "online"
export const domain = local ? process.env.TEST_DOMAIN! : credential("online.domain")
export const address = process.env.TEST_ADDRESS!
export const nodeId = process.env.TEST_SANDBOX!
export const siteUrl = `https://${domain}`
export const sandboxUrl = `https://${nodeId}.${domain}`

export const newAccount = process.env.TEST_NEW_ACCOUNT === "1"
export const account = newAccount ? savedAccount() : undefined
export const token = (
  local ? process.env.TEST_TOKEN : newAccount ? account?.token : tokenForUid(process.env.TEST_UID!)
)!
