import { expect } from "e2e"
import { LOCAL_USER, tokenOf } from "../support/account.ts"
import { apiFor } from "../support/api.ts"
import { test } from "../support/test.ts"

test("Join and leave the waitlist when all servers are full", { timeout: 180_000 }, async ({ api, app, screen }) => {
  const availability = () => api("GET", "/admission/api/v1/general_availability")
  const admin = apiFor(await tokenOf(1))
  const { status } = await admin("GET", "/admission/api/v1/host/state")
  const hosts = Object.keys(status).filter((host) => status[host] === "online")
  const toggle = async () => {
    for (const host of hosts) await admin("POST", `/admission/api/v1/host/toggle-status/${host}`)
  }

  await toggle()
  try {
    await test.step("ask for a notification", async () => {
      await expect.poll(async () => (await availability()).general_avail, { timeout: 90_000 }).toBe(0)
      await app.open("/pricing")
      await screen.getByRole("button", "Get notified").tap()
      const dialog = screen.getByRole("dialog", "Availability alerts")
      await dialog.getByRole("combobox").tap()
      await screen.getByRole("option", LOCAL_USER.email).tap()
      await dialog.getByRole("button", "Get notified").tap()
      await expect(screen.getByText("We’ll notify you when a spot opens.").first()).toBeVisible()
      expect((await availability()).on_waitlist).toBe(true)
    })

    await test.step("stop notifications", async () => {
      await screen.getByRole("button", "Stop notifications").tap()
      await expect(screen.getByText("You’ll no longer receive availability notifications.")).toBeVisible()
      await expect(screen.getByRole("button", "Get notified")).toBeVisible()
      expect((await availability()).on_waitlist).toBe(false)
    })
  } finally {
    await api("DELETE", "/admission/api/v1/waitlist")
    await toggle()
  }
})
