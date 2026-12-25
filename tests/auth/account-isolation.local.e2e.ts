import { expect } from "e2e"
import { tokenOf } from "../support/account.ts"
import { send } from "../support/api.ts"
import { provisionId } from "../support/assistants.ts"
import { sandboxUrl } from "../support/environment.ts"
import { test } from "../support/test.ts"

const SANDBOX_PAGES = [
  "/", "/file-browser/", "/web-browser/", "/web-browser-webrtc/", "/desktop/", "/mgr/api/v1/overview",
  "/file-api/api/files?dir=/", "/web-browser/api/tabs", "/openai-endpoint/v1/models", "/event/api/v1/crons"
]

test("Keep a sandbox closed to other accounts", async ({ api }) => {
  const other = { cookie: `JWT_Token=${await tokenOf(3)}` }
  const id = await provisionId(api)

  await test.step("open its pages with another account", async () => {
    for (const page of SANDBOX_PAGES) {
      expect((await send("GET", sandboxUrl + page, { headers: other })).status, page).toBe(403)
    }
  })

  await test.step("open its pages signed out", async () => {
    for (const page of SANDBOX_PAGES) {
      const { status, headers } = await send("GET", sandboxUrl + page)
      expect(status, page).toBe(302)
      expect(headers.location, page).toContain("/u/login?next=")
    }
  })

  await test.step("manage it with another account", async () => {
    const provisions = await send("GET", "/provision/api/v1/provisions?show_deleted=true&limit=100", { headers: other })
    expect(provisions.body.toString()).not.toContain(id)
    expect((await send("GET", `/provision/api/v1/sandbox/agents/${id}`, { headers: other })).status).toBe(403)
    expect((await send("DELETE", `/provision/api/v1/provision/${id}`, { headers: other })).status)
      .toBeGreaterThanOrEqual(400)
    expect(await provisionId(api)).toBe(id)
  })
})
