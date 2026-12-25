import { randomBytes } from "node:crypto"
import { networkInterfaces } from "node:os"
import type { WebFixtures } from "@e2e-dev/web"
import { expect, type Locator, type Screen } from "e2e"
import { needsCli, withHc } from "../support/cli.ts"
import { asAgent, inSandbox } from "../support/containers.ts"
import { address, nodeId, sandboxUrl } from "../support/environment.ts"
import { itemRow, openConsole, pick } from "../support/pages/console.ts"
import { test as base } from "../support/test.ts"

type Page = Pick<WebFixtures, "app" | "browser"> & { screen: Screen }
type Hc = Parameters<Parameters<typeof withHc>[0]>[0]

const OPTIONS = { tags: ["alone"], timeout: 240_000, ...needsCli() }
const EGRESS = `${sandboxUrl}/mgr/api/v1/browser`

const test = base.extend<{ egress: void }>({
  egress: async ({ api, id, tabs }, use) => {
    const config = "/config/wg_confs/wg0.conf"
    await inSandbox("wireguard-server", "cp", "-a", config, `/tmp/${id}`)
    await use()
    if ((await api("GET", `${EGRESS}/egress-switch`)).enabled) await api("DELETE", `${EGRESS}/egress-switch`)
    await inSandbox(
      "wireguard-server", "sh", "-c",
      `mv /tmp/${id} ${config} && wg-quick strip ${config} | wg syncconf wg0 /dev/stdin`
    )
    await tabs.ready()
  }
})

async function connect({ app, browser, screen }: Page, hc: Hc, presharedKey = ""): Promise<Locator> {
  const dialog = screen.getByRole("dialog", "Egress Proxy")
  const serverKey = dialog.getByLabel("Server WireGuard Public Key")
  await openConsole({ app, browser })
  await pick({ screen }, itemRow({ browser }, "Browser"), "Egress Proxy")
  await expect(serverKey).toHaveValue(/=$/)
  const endpoint = await dialog.getByLabel("Server WireGuard Endpoint").inputValue()
  const answers = [endpoint.replace(`${nodeId}-gateway-1`, address), await serverKey.inputValue(), presharedKey]
  const key = await hc.start(["proxy", "--quiet"], `${answers.join("\n")}\n`).line
  await dialog.getByLabel("Client WireGuard Public Key").fill(key)
  if (presharedKey) {
    await dialog.getByRole("button", "Advanced options").tap()
    await dialog.getByLabel(/^WireGuard Preshared Key/).fill(presharedKey)
  }
  await dialog.getByRole("switch", "Egress Switch").tap()
  await expect(dialog.getByText("Connected")).toBeVisible({ timeout: 90_000 })
  return dialog
}

test("Route browser traffic through your computer", OPTIONS, async ({
  app, browser, egress, id, screen, tabs, website
}) => {
  const computer = Object.values(networkInterfaces()).flatMap((addresses) => addresses!.map(({ address }) => address))
  const visitor = async (path: string) => {
    await tabs.ready()
    await tabs.open(website.url + path)
    await expect.poll(async () => (await website.visitors(path)).length, { timeout: 30_000 }).toBeGreaterThan(0)
    return (await website.visitors(path))[0]!
  }

  expect(computer).not.toContain(await visitor(`/${id}/before`))

  await withHc(async (hc) => {
    await test.step("connect the computer with hc proxy", async () => {
      await connect({ app, browser, screen }, hc)
    })

    await test.step("see websites visited from the computer", async () => {
      expect(computer).toContain(await visitor(`/${id}/through`))
    })
  })

  await test.step("load no pages while the computer is offline", async () => {
    const { command } = tabs.browse(id, `open ${website.url}/${id}/offline`).arguments
    const error = await asAgent("sh", "-c", command).catch(({ message }) => message)
    expect(error).toContain("net::ERR_")
    expect(await website.visitors(`/${id}/offline`)).toEqual([])
  })

  await test.step("turn it off and load pages again", async () => {
    const toggle = screen.getByRole("switch", "Egress Switch")
    await toggle.tap()
    await expect(toggle).toBeEnabled({ timeout: 60_000 })
    expect(computer).not.toContain(await visitor(`/${id}/after`))
  })
})

test("Connect your computer with a preshared key", OPTIONS, async ({ api, app, browser, egress, screen }) => {
  await withHc(async (hc) => {
    const dialog = await connect({ app, browser, screen }, hc, randomBytes(32).toString("base64"))
    expect((await api("GET", `${EGRESS}/egress-connect`)).has_preshared_key).toBe(true)
    await dialog.getByRole("switch", "Egress Switch").tap()
    await expect(dialog.getByText("Ready")).toBeVisible({ timeout: 60_000 })
  })
})
