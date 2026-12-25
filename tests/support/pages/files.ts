import type { WebFixtures } from "@e2e-dev/web"
import { expect, type Locator, type Screen } from "e2e"
import { sandboxUrl } from "../environment.ts"

type OnBrowser = Pick<WebFixtures, "browser">
type Page = OnBrowser & { screen: Screen }

export async function openFolder({ app }: Pick<WebFixtures, "app">, path: string): Promise<void> {
  await app.open(`${sandboxUrl}/file-browser/${path}/`)
}

export function entry({ browser }: OnBrowser, name: string): Locator {
  return browser.locator(".name-cell").filter({ hasText: name })
}

export async function select({ browser }: OnBrowser, name: string): Promise<void> {
  await entry({ browser }, name).tap()
  await expect(browser.locator(".path-breadcrumb")).toContainText(name)
}

export function tool({ browser }: OnBrowser, icon: string): Locator {
  return browser.locator(`.selected-actions .p-button:has(.pi-${icon})`)
}

export async function typeInEditor({ browser }: OnBrowser, text: string): Promise<void> {
  await browser.locator(".monaco-editor .view-lines").tap()
  await browser.keyboard.press("Control+End")
  await browser.keyboard.type(text)
}

export async function createEntry({ browser, screen }: Page, name: string, kind?: string): Promise<void> {
  if (kind) {
    await browser.locator(".p-splitbutton-dropdown").tap()
    await screen.getByRole("menuitem", kind).tap()
  } else {
    await screen.getByRole("button", "New").tap()
  }
  const dialog = screen.getByRole("dialog")
  await dialog.getByRole("textbox").fill(name)
  await dialog.getByRole("button", "Create").tap()
}

export async function rename({ browser, screen }: Page, name: string, newName: string): Promise<void> {
  await select({ browser }, name)
  await tool({ browser }, "pencil").tap()
  const dialog = screen.getByRole("dialog", "Rename")
  await dialog.getByRole("textbox").fill(newName)
  await dialog.getByRole("button", "Save").tap()
  await expect(entry({ browser }, newName)).toBeVisible()
}

export async function pictureWidth({ browser }: OnBrowser, selector: string): Promise<number> {
  return await browser.evaluate((query: string) =>
    document.querySelector<HTMLImageElement>(query)?.naturalWidth ?? 0, selector)
}

export async function fillsWindow({ browser }: OnBrowser, selector: string): Promise<boolean> {
  return await browser.evaluate((query: string) => {
    const { width, height } = document.querySelector(query)!.getBoundingClientRect()
    const { clientWidth, clientHeight } = document.documentElement
    return width === clientWidth && height === clientHeight
  }, selector)
}
