import { central } from "./containers.ts"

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
