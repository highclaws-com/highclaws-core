import type { WebFixtures } from "@e2e-dev/web"
import { expect, type Screen } from "e2e"
import { sandboxUrl } from "../environment.ts"

type Page = Pick<WebFixtures, "app"> & { screen: Screen }

export async function openHome({ app, screen }: Page, url = sandboxUrl): Promise<void> {
  const start = screen.getByRole("button", "Let's go")
  await app.open(url)
  await expect(screen.getByPlaceholder(/^Message /)).toBeVisible()
  if (await start.isVisible()) {
    await screen.getByRole("checkbox", "Don't show this again").check()
    await start.tap()
  }
}

export async function sendFromHome({ screen }: Pick<Page, "screen">, text: string): Promise<void> {
  await screen.getByPlaceholder(/^Message /).fill(text)
  await screen.getByRole("button", /^Send/).tap()
}

export async function talkTo({ browser, screen }: Pick<WebFixtures, "browser"> & Pick<Page, "screen">, name: string) {
  await browser.locator(".who-button").tap()
  await browser.locator(".who-menu li").filter({ hasText: name }).tap()
  await expect(screen.getByPlaceholder(`Message ${name}…`)).toBeVisible()
  await screen.getByRole("button", /New chat/).tap()
}
