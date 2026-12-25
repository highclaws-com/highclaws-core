import { expect } from "e2e"
import { asAgent } from "../support/containers.ts"
import { credential, needs } from "../support/credentials.ts"
import { openHome, sendFromHome } from "../support/pages/home.ts"
import { test } from "../support/test.ts"
import { untilTunnel } from "../support/tunnel.ts"

const terminal = (command: string, background = false) => ({ tool: "terminal", arguments: { command, background } })

test("Refuse a made-up Cloudflare Tunnel token", async ({ ai, app, id, screen }) => {
  await ai.script(id, [
    terminal("timeout 20 cloudflared tunnel run --token made-up"),
    { text: "Cloudflare does not accept this token." }
  ])
  await openHome({ app, screen })
  await sendFromHome({ screen }, `Publish my website with this tunnel token: made-up [${id}]`)
  await expect(screen.getByText("Cloudflare does not accept this token.")).toBeVisible({ timeout: 60_000 })
  expect((await ai.requests(id)).at(-1)!.messages.at(-1)!.content).toContain("Provided Tunnel token is not valid")
})

test("Publish on your own domain", {
  timeout: 300_000, ...needs("cloudflare.tunnel_token", "cloudflare.hostname")
}, async ({ ai, app, id, screen, worktree }) => {
  const site = `/worktrees/${worktree}/site`
  const log = `/tmp/${id}.tunnel`
  const token = credential("cloudflare.tunnel_token")
  await ai.script(id, [
    { tool: "write_file", arguments: { path: `${site}/index.html`, content: `<h1>Sunny Kitchen ${id}</h1>` } },
    terminal(`python3 -m http.server 8078 --directory ${site}`, true),
    terminal(`cloudflared tunnel run --token ${token} > ${log} 2>&1`, true),
    terminal(untilTunnel(log)),
    { text: "Your website is on your domain. Its port is 8078." }
  ])

  try {
    await test.step("ask the assistant to publish the website", async () => {
      await openHome({ app, screen })
      await sendFromHome({ screen }, `Publish ${site} with this tunnel token: ${token} [${id}]`)
      await expect(screen.getByText("Your website is on your domain. Its port is 8078."))
        .toBeVisible({ timeout: 120_000 })
    })

    await test.step("open the domain from outside, signed out", () =>
      expect.poll(async () => (await fetch(`https://${credential("cloudflare.hostname")}/`)).text(), {
        timeout: 90_000
      }).toContain(`Sunny Kitchen ${id}`))
  } finally {
    await asAgent("sh", "-c", `pkill -f "[h]ttp.server 8078"; pkill -f "[c]loudflared tunnel run"; rm -f ${log}`)
  }
})
