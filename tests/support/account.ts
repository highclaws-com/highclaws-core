import { apiFor } from "./api.ts"
import { central } from "./containers.ts"

export const LOCAL_USER = { email: "test@test.local", password: "test" }

export async function tokenOf(uid: number): Promise<string> {
  const url = `http://localhost:8000/internal/jwt/${uid}`
  const answer = await central("rq_api", "curl", "-sSf", "-H", "X-User-Uid: 1", url)
  return JSON.parse(answer).token
}

export async function createInviteCode(): Promise<string> {
  const admin = apiFor(await tokenOf(1))
  const bonus = { trial_hours_addition: 2, model_quota_dollars_addition: 3 }
  return (await admin("POST", "/admission/api/v1/code/generate", bonus)).code
}
