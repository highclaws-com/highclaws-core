import { spawn, type ChildProcess } from "node:child_process"
import { once } from "node:events"
import { mkdtemp, rm } from "node:fs/promises"
import { tmpdir } from "node:os"
import path from "node:path"
import { createInterface } from "node:readline"
import type { BrowserProvider } from "@e2e-dev/web"
import { chromium } from "playwright-core"

export function chromiumFor(domain: string, address: string): BrowserProvider {
  const browsers = new Map<string, ChildProcess>()

  return {
    name: "chromium",
    async acquire() {
      const profile = await mkdtemp(path.join(tmpdir(), "tests-chromium-"))
      const browser = spawn(chromium.executablePath(), [
        ...(process.env.TEST_HEADED ? [] : ["--headless=new", "--hide-scrollbars", "--mute-audio"]),
        "--no-sandbox",
        "--no-first-run",
        "--no-default-browser-check",
        "--password-store=basic",
        "--autoplay-policy=no-user-gesture-required",
        "--ignore-certificate-errors",
        `--host-resolver-rules=MAP ${domain} ${address}, MAP *.${domain} ${address}`,
        "--remote-debugging-port=0",
        `--user-data-dir=${profile}`,
        "about:blank"
      ], { stdio: ["ignore", "ignore", "pipe"] })
      browsers.set(profile, browser)

      const errors: string[] = []
      for await (const text of createInterface({ input: browser.stderr! })) {
        const cdpEndpoint = text.match(/^DevTools listening on (ws:\S+)/)?.[1]
        if (cdpEndpoint) {
          browser.stderr!.resume()
          return { id: profile, cdpEndpoint }
        }
        errors.push(text)
      }
      throw new Error(`Chromium did not start: ${errors.join("\n")}`)
    },
    async release({ id }) {
      const browser = browsers.get(id)!
      if (browser.exitCode === null && browser.signalCode === null) {
        browser.kill()
        await once(browser, "exit")
      }
      await rm(id, { recursive: true, force: true, maxRetries: 5 })
    }
  }
}
