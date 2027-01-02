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

export const local = process.env.TEST_MODE !== "online"
export const domain = local ? process.env.TEST_DOMAIN! : credential("online.domain")
export const address = process.env.TEST_ADDRESS!
export const nodeId = process.env.TEST_SANDBOX!
export const siteUrl = `https://${domain}`
export const sandboxUrl = `https://${nodeId}.${domain}`

export const newAccount = Boolean(process.env.TEST_ACCOUNT_FILE)
export const account = newAccount ? savedAccount() : undefined
export const token = (
  local ? process.env.TEST_TOKEN : newAccount ? account?.token : credentials.get("online.login_code")
)!
export const uid = !local && !newAccount && token
  ? Number(JSON.parse(Buffer.from(token.split(".")[1]!, "base64url").toString()).uid)
  : undefined
export const sandboxId = process.env.TEST_SANDBOX_FILE && readFileSync(process.env.TEST_SANDBOX_FILE, "utf8")
