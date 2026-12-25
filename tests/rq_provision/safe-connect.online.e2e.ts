import { expect } from "e2e"
import { needsCli, withHc } from "../support/cli.ts"
import { needsAccount, test } from "../support/online.ts"
import { openConsole, pick, sandboxRow } from "../support/pages/console.ts"

test("Connect a computer with Safe Connect", { timeout: 300_000, ...needsCli(), ...needsAccount() }, async ({
  api, app, browser, id, sandbox, screen
}) => {
  const clients = `${sandbox.url}/mgr/api/v1/ssh/clients`
  const [laptop, desktop] = [id, `${id}-2`]
  const row = (name: string) => `[role=dialog] .flex:has(> .tunnel-name:text-is("${name}"))`
  const device = (name: string) => browser.locator(row(name))
  const connected = (name: string) => browser.locator(`${row(name)} .pi-circle-fill.connected`)
  const copyEndpoint = async (name: string) => {
    await device(name).getByRole("button", "Copy").tap()
    return await browser.evaluate(() => navigator.clipboard.readText())
  }

  try {
    await test.step("see invalid labels refused, then add two computers", async () => {
      const label = screen.getByPlaceholder("my-laptop")
      const add = screen.getByRole("button", "Add")
      await openConsole({ app, browser }, sandbox.name)
      await pick({ screen }, sandboxRow({ browser }, sandbox.name), "Connect Computer", "Safe Connect")
      for (const invalid of ["My Laptop", "a".repeat(33)]) {
        await label.fill(invalid)
        await expect(screen.getByText(/^Use 1-32 lowercase letters, digits or "-"/)).toBeVisible()
        await expect(add).toBeDisabled()
      }
      for (const name of [laptop, desktop]) {
        await label.fill(name)
        await add.tap()
        await expect(device(name)).toBeVisible()
        await expect(connected(name)).toBeHidden()
      }
    })

    await withHc((onLaptop) => withHc(async (onDesktop) => {
      const desktopTunnel = await test.step("connect both and see their dots turn green", async () => {
        onLaptop.start(["safe-expose"], await copyEndpoint(laptop))
        const tunnel = onDesktop.start(["safe-expose"], await copyEndpoint(desktop))
        await expect(connected(laptop)).toBeVisible({ timeout: 90_000 })
        await expect(connected(desktop)).toBeVisible({ timeout: 90_000 })
        return tunnel
      })

      await test.step("rotate the laptop's key, which ends its connection and the old key", async () => {
        await browser.locator(`${row(laptop)} button:has(.pi-refresh)`).tap()
        await expect(connected(laptop)).toBeHidden({ timeout: 90_000 })
        const refused = await onLaptop.run(["safe-expose"]).catch(({ stderr }) => stderr)
        expect(refused).toContain("Permission denied")
      })

      const laptopTunnel = await test.step("connect it with the new key", async () => {
        const tunnel = onLaptop.start(["safe-expose", "--reset"], await copyEndpoint(laptop))
        await expect(connected(laptop)).toBeVisible({ timeout: 90_000 })
        return tunnel
      })

      await test.step("remove the laptop, which closes its tunnel but not the other one", async () => {
        await browser.locator(`${row(laptop)} button:has(.pi-trash)`).tap()
        await expect(device(laptop)).toBeHidden()
        await expect.poll(laptopTunnel.running, { timeout: 30_000 }).toBe(false)
        expect(desktopTunnel.running()).toBe(true)
      })
    }))
  } finally {
    const { clients: left } = await api("GET", clients)
    for (const { name } of left) {
      if ([laptop, desktop].includes(name)) await api("DELETE", `${clients}/${name}`)
    }
  }
})

test("Stay connected after a key rotation", { timeout: 300_000, ...needsCli(), ...needsAccount() }, async ({
  api, app, browser, id, sandbox, screen
}) => {
  const clients = `${sandbox.url}/mgr/api/v1/ssh/clients`
  const row = `[role=dialog] .flex:has(> .tunnel-name:text-is("${id}"))`
  const connected = browser.locator(`${row} .pi-circle-fill.connected`)
  const device = async () =>
    (await api("GET", clients)).clients.find(({ name }: { name: string }) => name === id)

  try {
    await withHc(async (hc) => {
      await test.step("log in through the browser", async () => {
        await app.open("/u/login?next=%2Fu%2Fcode")
        await screen.getByRole("button", "Copy code").tap()
        await expect(screen.getByRole("button", "Copied")).toBeVisible()
        await hc.run(["auth", "login"], await browser.evaluate(() => navigator.clipboard.readText()))
      })

      const tunnel = await test.step("connect by sandbox and see the dot turn green", async () => {
        const started = hc.start(["safe-expose", "--id", sandbox.id, id])
        await openConsole({ app, browser }, sandbox.name)
        await pick({ screen }, sandboxRow({ browser }, sandbox.name), "Connect Computer", "Safe Connect")
        await expect(connected).toBeVisible({ timeout: 90_000 })
        return started
      })

      await test.step("rotate the key and see it reconnect with the new one", async () => {
        await browser.locator(`${row} button:has(.pi-refresh)`).tap()
        await expect(screen.getByText("Access credential rotated successfully.")).toBeVisible({ timeout: 30_000 })
        await expect.poll(async () => (await device())?.connected, { timeout: 90_000 }).toBe(true)
      })

      await test.step("remove it, which stops the command and keeps it removed", async () => {
        await browser.locator(`${row} button:has(.pi-trash)`).tap()
        await expect.poll(tunnel.running, { timeout: 60_000 }).toBe(false)
        expect(await device()).toBeUndefined()
      })
    })
  } finally {
    if (await device()) await api("DELETE", `${clients}/${id}`)
  }
})
