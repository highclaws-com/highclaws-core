import { setTimeout } from "node:timers/promises"
import { expect } from "e2e"
import { test } from "@e2e-dev/web"

test("Slow page", async ({ app, screen }) => {
  await test.step("open the page", () => app.open("/"))
  await test.step("wait for the index", () => setTimeout(1_500))
  await test.step("check the heading", () =>
    expect(screen.getByRole("heading", process.env.TEST_SAMPLE_SITE!.split(":")[0]!)).toBeVisible())
})
