import { expect } from "e2e"
import { asAgent } from "../support/containers.ts"
import { openHome, sendFromHome } from "../support/pages/home.ts"
import { test } from "../support/test.ts"
import { tunnelAddress, tunnelReachable, untilTunnel } from "../support/tunnel.ts"

test("Share a site with a temporary public link", { timeout: 240_000 }, async ({
  ai, app, files, id, screen, worktree
}) => {
  const site = `/worktrees/${worktree}/site`
  const log = `/tmp/${id}.tunnel`
  const terminal = (command: string, background = false) => ({ tool: "terminal", arguments: { command, background } })
  await ai.script(id, [
    { tool: "write_file", arguments: { path: `${site}/index.html`, content: `<h1>Sunny Kitchen ${id}</h1>` } },
    terminal(`python3 -m http.server 8076 --directory ${site}`, true),
    terminal(`cloudflared tunnel --url http://127.0.0.1:8076 > ${log} 2>&1`, true),
    terminal(untilTunnel(log)),
    { text: "Your site has a public link." }
  ])

  try {
    const link = await test.step("ask the assistant for a link", async () => {
      await openHome({ app, screen })
      await sendFromHome({ screen }, `Give me a temporary public link [${id}]`)
      await expect(screen.getByText("Your site has a public link.")).toBeVisible({ timeout: 90_000 })
      return tunnelAddress((await ai.requests(id)).at(-1)!.messages.at(-1)!.content)
    })
    const seen = async () => (await fetch(link)).text()

    await test.step("open it from outside, signed out", async () => {
      await tunnelReachable(link)
      await expect.poll(seen, { timeout: 60_000 }).toContain(`Sunny Kitchen ${id}`)
    })

    await test.step("change the site and see it there at once", async () => {
      await files.write(`/${worktree}/site/index.html`, `<h1>Rainy Kitchen ${id}</h1>`)
      expect(await seen()).toContain(`Rainy Kitchen ${id}`)
    })
  } finally {
    await asAgent("sh", "-c", `pkill -f "[1]27.0.0.1:8076"; pkill -f "[h]ttp.server 8076"; rm -f ${log}`)
  }
})
