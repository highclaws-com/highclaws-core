import { setTimeout } from "node:timers/promises"
import { expect } from "e2e"
import { test } from "@e2e-dev/web"

const host = `sandbox-1.${process.env.TEST_SAMPLE_SITE!.split(":")[0]}`

test("Page on another host", async ({ app, screen }) => {
  await test.step("open the sandbox address", () => app.open(`https://${host}/`))
  await test.step("wait for the reply", () => setTimeout(1_000))
  await expect(screen.getByRole("heading", host)).toBeVisible()
})

test("Missing heading", async ({ app, screen }) => {
  await test.step("look for a heading that is not there", async () => {
    await app.open("/")
    await expect(screen.getByRole("heading", "Nothing")).toBeVisible()
  })
})
