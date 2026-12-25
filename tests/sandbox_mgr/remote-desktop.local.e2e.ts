import { expect } from "e2e"
import { send, type Api } from "../support/api.ts"
import { inSandbox } from "../support/containers.ts"
import { address, sandboxUrl, token } from "../support/environment.ts"
import { shareDesktop } from "../support/mocks/desktop.ts"
import { openConsole, pick, sandboxRow } from "../support/pages/console.ts"
import { test } from "../support/test.ts"

type Computer = Awaited<ReturnType<typeof shareDesktop>>

async function withComputer(api: Api, name: string, use: (computer: Computer) => Promise<void>): Promise<void> {
  const computer = await shareDesktop(address)
  const { body } = await send("POST", `${sandboxUrl}/desktop/api/tokens`, {
    headers: { "content-type": "application/x-www-form-urlencoded", cookie: `JWT_Token=${token}` }
  })
  const { authToken } = JSON.parse(body.toString())
  await api("POST", `${sandboxUrl}/desktop/api/session/data/postgresql/connections?token=${authToken}`, {
    parentIdentifier: "ROOT",
    name,
    protocol: "vnc",
    parameters: { hostname: address, port: String(computer.port) },
    attributes: {}
  })
  try {
    await use(computer)
  } finally {
    const database = await inSandbox("sandbox_mgr", "printenv", "GUACAMOLE_DB_NAME")
    const removal = `delete from guacamole_connection where connection_name = '${name}'`
    await inSandbox("db", "psql", "-U", "postgres", "-d", database, "-c", removal)
    await computer.close()
  }
}

test("Use Remote Desktop", { timeout: 300_000 }, async ({ api, app, browser, id, screen }) => {
  const dialog = screen.getByRole("dialog", "Remote Desktop")
  const proxy = dialog.getByRole("switch", "Allow sandbox to proxy remote desktop")
  const controlPanel = dialog.getByRole("button", "Control Panel")
  const service = `${sandboxUrl}/mgr/api/v1/guacamole`
  const turnOn = async () => {
    await proxy.tap()
    await expect(controlPanel).toBeEnabled({ timeout: 150_000 })
  }
  const { guacamole: before } = await api("GET", `${sandboxUrl}/mgr/api/v1/overview`)
  await api("DELETE", service)

  try {
    await test.step("turn it on and copy the prompt for the assistant", async () => {
      await openConsole({ app, browser })
      await pick({ screen }, sandboxRow({ browser }), "Connect Computer", "Remote Desktop")
      await turnOn()
      await expect(dialog).toContainText("Please send the following instructions to your sandbox AI assistant")
      await browser.locator("#remote_desktop_prompt + button").tap()
      expect(await browser.evaluate(() => navigator.clipboard.readText()))
        .toBe(await dialog.getByRole("textbox").inputValue())
    })

    await withComputer(api, id, async (computer) => {
      await test.step("see and use a computer's screen without a second login", async () => {
        const panel = await browser.waitForPopup(() => controlPanel.tap())
        await screen.getByText(id).last().tap({ timeout: 30_000 })
        await expect.poll(() => browser.evaluate(() =>
          [...document.querySelectorAll("canvas")].some((canvas) => {
            const middle = canvas.getContext("2d")?.getImageData(canvas.width / 2, canvas.height / 2, 1, 1).data ?? []
            const [red = 0, green = 0, blue = 0] = middle
            return red > 200 && green < 50 && blue < 50
          })), { timeout: 30_000 }).toBe(true)
        await screen.tapAt({ x: "50%", y: "50%" })
        await expect.poll(() => computer.clicks.length).toBeGreaterThan(0)
        await browser.keyboard.type("hello")
        await expect.poll(() => computer.typed.join("")).toBe("hello")
        await panel.close()
      })

      await test.step("turn it off", async () => {
        await proxy.tap()
        await expect(proxy).toBeEnabled({ timeout: 60_000 })
        await expect(controlPanel).toBeHidden()
        const answer = await send("GET", `${sandboxUrl}/desktop/`, {
          headers: { cookie: `JWT_Token=${token}` }, signal: AbortSignal.timeout(15_000)
        }).then(({ status }) => status, () => "no answer")
        expect([502, 504, "no answer"]).toContain(answer)
      })

      await test.step("turn it on again and find the computer still there", async () => {
        await turnOn()
        await browser.waitForPopup(() => controlPanel.tap())
        await expect(screen.getByText(id).last()).toBeVisible({ timeout: 30_000 })
      })
    })
  } finally {
    await api(before.status === "ok" ? "PUT" : "DELETE", service)
  }
})
