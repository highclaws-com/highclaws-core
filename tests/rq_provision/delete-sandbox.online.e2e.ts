import { setTimeout } from "node:timers/promises"
import { finished, send } from "../support/api.ts"
import { newAccount, sandboxId, token } from "../support/environment.ts"
import { test } from "../support/online.ts"

test("Delete the temporary sandbox", {
  tags: ["last"], timeout: 1_500_000,
  skip: newAccount || !sandboxId ? "needs a temporary sandbox on the existing account" : undefined
}, async ({ api }) => {
  const url = `/provision/api/v1/provision/${sandboxId}`
  for (;;) {
    const { status, body } = await send("DELETE", url, { headers: { cookie: `JWT_Token=${token}` } })
    if (status === 409) {
      await setTimeout(5_000)
    } else {
      if (status !== 200) throw new Error(`DELETE ${url} answered ${status}: ${body}`)
      await finished(api, JSON.parse(body.toString()).delete_job_id, 300)
      break
    }
  }
})
