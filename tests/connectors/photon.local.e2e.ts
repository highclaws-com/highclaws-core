import { expect } from "e2e"
import { platformState } from "../support/messaging.ts"
import { startConnection } from "../support/pages/connections.ts"
import { toggleConnection } from "../support/pages/console.ts"
import { test } from "../support/test.ts"

test("Connect Photon for iMessage", { tags: ["alone"] }, async ({ app, browser, connections, id, screen }) => {
  await test.step("save a private line", async () => {
    const dialog = await startConnection({ app, screen }, "Connectors", "Photon (iMessage)")
    await dialog.getByLabel("Project ID").fill(`sp-${id}`)
    await dialog.getByLabel("Project Secret").fill(`secret-${id}`)
    await dialog.getByRole("button", "Advanced options").tap()
    await dialog.getByLabel("Let anyone use this bot").uncheck()
    await dialog.getByLabel(/Allowed Users/).fill("202 555 0123")
    await dialog.getByRole("button", "Connect").tap()
    await expect(dialog).toContainText("Allowed Users format is invalid")
    await dialog.getByLabel(/Allowed Users/).fill("+12025550123")
    await dialog.getByRole("button", "Connect").tap()
    await expect(dialog).toBeHidden()
    await connections.nameNewest("connectors", id)
  })

  await test.step("assign it to the assistant", async () => {
    await toggleConnection({ app, browser, screen }, "Connect Messaging App", id, "Default_Assistant")
    const [saved] = await connections.list("connectors")
    expect((await connections.assigned("connectors")).default).toEqual([saved!.id])
  })

  await test.step("let the assistant reach Photon, which refuses the made-up project", () =>
    expect.poll(() => platformState("photon"), { timeout: 60_000 }).toMatch(/^retrying/))
})
