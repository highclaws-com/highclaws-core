import { execFile } from "node:child_process"
import { fileURLToPath } from "node:url"
import { promisify } from "node:util"
import type { Api } from "./api.ts"
import { central } from "./containers.ts"
import { isNewAddress } from "./mail.ts"

const ROOT = fileURLToPath(new URL("../../", import.meta.url))
const ACTIVE = ["active", "trialing", "past_due"]
const execute = promisify(execFile)

export const LOCAL_USER = { email: "test@test.local", password: "test" }

export async function asAdmin(
  service: string, method: string, path: string, body?: unknown
): Promise<any> {
  const answer = await central(
    service, "curl", "-sSf", "-X", method, "-H", "X-User-Uid: 1",
    ...(body === undefined ? [] : ["-H", "Content-Type: application/json", "-d", JSON.stringify(body)]),
    `http://localhost:8000${path}`
  )
  return JSON.parse(answer)
}

export async function tokenOf(uid: number): Promise<string> {
  return (await asAdmin("rq_api", "GET", `/internal/jwt/${uid}`)).token
}

export async function createInviteCode(): Promise<string> {
  const bonus = { trial_hours_addition: 2, model_quota_dollars_addition: 3 }
  return (await asAdmin("admission", "POST", "/internal/code/generate", bonus)).code
}

export async function resetTrial(api: Api): Promise<void> {
  const { stdout } = await execute("hc", ["admin", "invite", "generate", "--trial_hours_addition", "0"], { cwd: ROOT })
  await api("POST", "/admission/api/v1/code/redeem", { invite_code: JSON.parse(stdout).code })
}

export async function deleteAccount(api: Api): Promise<void> {
  const { subscription, verified_email: email } = await api("GET", "/billing/api/v1/subscription")
  if (subscription && !isNewAddress(email)) {
    throw new Error(`${email} has had a plan, so it is not an account that these tests created`)
  }
  if (ACTIVE.includes(subscription?.paygate_status)) {
    await api("DELETE", "/billing/api/v1/subscription", { immediate: true })
  }
  const { pass, errcode } = await api("POST", "/billing/api/v1/delete_account")
  if (!pass) throw new Error(`Could not delete the account of ${email}: ${errcode}`)
}
