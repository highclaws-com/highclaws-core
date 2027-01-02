import type { WebFixtures } from "@e2e-dev/web"
import { expect, type Locator, type Screen } from "e2e"

type OnBrowser = Pick<WebFixtures, "browser">
type OnScreen = { screen: Screen }

const sandboxSelector = (url: string) =>
  `tr[aria-level='1']:has-text('Ready')` + (url ? `:has(a[href^="${url}/"])` : "")

export async function openConsole(
  { app, browser }: Pick<WebFixtures, "app" | "browser">, sandbox = ""
): Promise<void> {
  await app.open("/console/sandbox")
  await browser.locator(`${sandboxSelector(sandbox)} .p-treetable-node-toggle-button`).tap()
}

export function sandboxRow({ browser }: OnBrowser, sandbox = ""): Locator {
  return browser.locator(sandboxSelector(sandbox))
}

export function itemRow({ browser }: OnBrowser, text: string): Locator {
  return browser.locator("tr[aria-level='2']").filter({ hasText: text })
}

export async function pick({ screen }: OnScreen, row: Locator, ...path: string[]): Promise<void> {
  await row.getByRole("button").last().tap()
  for (const name of path) await screen.getByRole("menuitem", name).tap()
}

export async function create({ screen }: OnScreen, title: string, name: string): Promise<void> {
  const dialog = screen.getByRole("dialog", title)
  await dialog.getByLabel("Name").fill(name)
  await dialog.getByRole("button", "Create").tap()
  await expect(dialog).toBeHidden()
}

export async function confirm({ screen }: OnScreen, title: string): Promise<void> {
  const dialog = screen.getByRole("dialog", title)
  await dialog.getByRole("button", "Confirm").tap()
  await expect(dialog).toBeHidden()
}

export async function turnTo({ browser, screen }: OnBrowser & OnScreen, card: string): Promise<void> {
  await expect(browser.locator(card)).toHaveCount(1)
  while (await browser.locator(`.p-carousel-item[aria-hidden] ${card}`).count() > 0) {
    await screen.getByRole("button", "Next Page").tap()
  }
}

export async function connectionPicker(page: OnBrowser & OnScreen, assistant: string): Promise<Locator> {
  const card = `.profile-card:has-text("${assistant}")`
  await turnTo(page, card)
  return page.browser.locator(`${card} .p-multiselect`)
}

const CONNECTION_DIALOGS = {
  "Connect Messaging App": { submit: "Confirm", done: "Messaging app bindings updated." },
  "Grant Vault Access": { submit: "Grant", done: "Access updated." }
}

export async function toggleConnection(
  { app, browser, screen }: Pick<WebFixtures, "app" | "browser"> & OnScreen,
  title: keyof typeof CONNECTION_DIALOGS,
  connections: string | string[],
  assistants: string | string[],
  { result }: { result?: string } = {}
): Promise<void> {
  const { submit, done } = CONNECTION_DIALOGS[title]
  await openConsole({ app, browser })
  await pick({ screen }, sandboxRow({ browser }), title)
  const options = [connections].flat().map((connection) => screen.getByRole("option", connection))
  for (const assistant of [assistants].flat()) {
    await (await connectionPicker({ browser, screen }, assistant)).tap()
    await expect(browser.locator(".p-multiselect-overlay:not(.p-anchored-overlay-enter-active)")).toBeVisible()
    for (const option of options) await option.tap()
    await screen.getByRole("dialog", title).getByText(title).tap()
    await expect(options[0]!).toBeHidden()
  }
  await screen.getByRole("dialog", title).getByRole("button", submit).tap()
  await expect(screen.getByText(result ?? done)).toBeVisible({ timeout: 60_000 })
}
