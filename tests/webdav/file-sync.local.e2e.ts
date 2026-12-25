import { expect } from "e2e"
import { send } from "../support/api.ts"
import { inSandbox } from "../support/containers.ts"
import { address, nodeId } from "../support/environment.ts"
import { itemRow, openConsole, pick } from "../support/pages/console.ts"
import { test } from "../support/test.ts"

const LOCAL_NAME = `${nodeId}-gateway-1`

test("Sync files with your computer", { tags: ["alone"] }, async ({ app, browser, files, screen, worktree }) => {
  const dialog = screen.getByRole("dialog", "File Sync")
  const webdavAddress = dialog.getByLabel("WebDAV Address")
  const basic = (password: string) => `Basic ${Buffer.from(`rsync:${password}`).toString("base64")}`
  const copy = async (button: string) => {
    await browser.locator(button).tap()
    return await browser.evaluate(() => navigator.clipboard.readText())
  }
  await files.write(`/${worktree}/from-sandbox.txt`, "Hello computer")
  await files.createFolder(`/${worktree}`, "trip")
  await files.write(`/${worktree}/trip/plan.txt`, "Lisbon")

  const password = await test.step("open File Sync and copy the password", async () => {
    await openConsole({ app, browser })
    await pick({ screen }, itemRow({ browser }, worktree), "Sync Local Files")
    return await copy("[role=dialog] .p-buttongroup button:has(.pi-copy)")
  })

  await test.step("sync through an HTTPS network drive", async () => {
    const drive = await copy("#file_access_address + button")
    const headers = { authorization: basic(password) }
    expect(drive).toMatch(/^https:/)
    expect((await send("GET", `${drive}/from-sandbox.txt`, { headers })).body.toString()).toBe("Hello computer")
    await send("PUT", `${drive}/simple.txt`, { headers, body: "Hello from Simple Mode" })
    expect((await files.read(`/${worktree}/simple.txt`)).toString()).toBe("Hello from Simple Mode")
  })

  await test.step("see a file above the size limit refused there", async () => {
    const limit = Number.parseInt(await inSandbox("gateway", "printenv", "GATEWAY_MAX_BODY_SIZE"))
    const { status } = await send("PUT", `${await webdavAddress.inputValue()}/movie.mov`, {
      headers: { authorization: basic(password) }, body: Buffer.alloc(limit * 1024 * 1024 + 1)
    })
    expect(status).toBe(413)
    expect(await files.names(`/${worktree}`)).not.toContain("movie.mov")
  })

  await test.step("sync through an HTTP network drive", async () => {
    await dialog.getByRole("button", "Intermediate Mode").tap()
    const drive = (await webdavAddress.inputValue()).replace(LOCAL_NAME, address)
    const headers = { authorization: basic(password) }
    expect(drive).toMatch(/^http:/)
    expect(await (await fetch(`${drive}/from-sandbox.txt`, { headers })).text()).toBe("Hello computer")
    await fetch(`${drive}/intermediate.txt`, { method: "PUT", headers, body: "Hello from Intermediate Mode" })
    expect((await files.read(`/${worktree}/intermediate.txt`)).toString()).toBe("Hello from Intermediate Mode")
  })

  const example = await test.step("sync with rsync", async () => {
    await dialog.getByRole("button", "Advanced Mode").tap()
    const example = (await copy(".cmd-block + button")).replace(LOCAL_NAME, address)
    const url = example.match(/rsync:\S+/)![0]
    expect(await inSandbox("rsync", "sh", "-c", example)).toContain(worktree)
    expect(await inSandbox("rsync", "sh", "-c", `${example}/`)).toContain("from-sandbox.txt")
    const plan = await inSandbox("rsync", "sh", "-ec", `
      ${example} > /dev/null
      trap "rm -r /tmp/${worktree}" EXIT
      mkdir /tmp/${worktree}
      cd /tmp/${worktree}
      rsync -av ${url}/ ./practice-copy/ > /dev/null
      cp ./practice-copy/from-sandbox.txt ./practice-copy/advanced.txt
      rsync -av ./practice-copy/advanced.txt ${url}/ > /dev/null
      cat ./practice-copy/trip/plan.txt`)
    expect(plan).toBe("Lisbon")
    expect((await files.read(`/${worktree}/advanced.txt`)).toString()).toBe("Hello computer")
    return example
  })

  await test.step("rotate the token", async () => {
    await dialog.getByRole("button", "Simple Mode").tap()
    const drive = `${await webdavAddress.inputValue()}/from-sandbox.txt`
    await browser.locator("[role=dialog] button:has(.pi-refresh)").tap()
    await expect(dialog.getByLabel("Password")).not.toHaveValue(password)
    const renewed = await dialog.getByLabel("Password").inputValue()
    await expect.poll(async () => (await send("GET", drive, { headers: { authorization: basic(renewed) } })).status, {
      timeout: 60_000
    }).toBe(200)
    expect((await send("GET", drive, { headers: { authorization: basic(password) } })).status).toBe(401)
    const refused = await inSandbox("rsync", "sh", "-c", `${example}/`).catch(({ message }) => message)
    expect(refused).toContain("auth failed")
    await expect.poll(() => files.names(`/${worktree}`).catch(() => []), { timeout: 60_000 })
      .toContain("from-sandbox.txt")
  })
})
