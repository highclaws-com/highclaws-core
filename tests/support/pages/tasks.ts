import type { WebFixtures } from "@e2e-dev/web"
import { expect, type Locator, type Screen } from "e2e"
import { sandboxUrl } from "../environment.ts"

type Page = Pick<WebFixtures, "browser"> & { screen: Screen }

export async function openTasks({ app }: Pick<WebFixtures, "app">): Promise<void> {
  await app.open(`${sandboxUrl}/scheduled/`)
}

export function taskRow({ screen }: Pick<Page, "screen">, name: string): Locator {
  return screen.getByRole("row").filter({ hasText: name })
}

export async function untilCompleted({ screen }: Pick<Page, "screen">, name: string): Promise<void> {
  await expect(async () => {
    await screen.getByRole("button", "Refresh").tap()
    await expect(taskRow({ screen }, name)).toContainText(/ran 1 time.*Completed/, { timeout: 1_000 })
  }).toPass({ timeout: 30_000 })
}

export async function manage({ browser, screen }: Page, name: string, action: string): Promise<void> {
  await taskRow({ screen }, name).getByRole("button", "More actions").tap()
  await browser.locator(".popover-menu-item").filter({ hasText: action }).tap()
}
