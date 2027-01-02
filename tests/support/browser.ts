import { spawn, type ChildProcess } from "node:child_process"
import { once } from "node:events"
import { existsSync } from "node:fs"
import { mkdtemp, rm } from "node:fs/promises"
import { tmpdir } from "node:os"
import path from "node:path"
import { createInterface } from "node:readline"
import { fileURLToPath } from "node:url"
import type { BrowserLease, BrowserProvider } from "@e2e-dev/web"
import { chromium } from "playwright-core"

const PROFILE = fileURLToPath(new URL("../.e2e/profile", import.meta.url))
const browsers = new Map<string, ChildProcess>()

function open(profile: string, ...options: string[]): ChildProcess {
  return spawn(chromium.executablePath(), [
    "--no-sandbox",
    "--no-first-run",
    "--no-default-browser-check",
    "--password-store=basic",
    `--user-data-dir=${profile}`,
    ...options
  ], { env: { ...process.env, LANGUAGE: "en_US" }, stdio: ["ignore", "ignore", "pipe"] })
}

async function start(profile: string, ...options: string[]): Promise<BrowserLease> {
  const browser = open(profile, ...options, "--remote-debugging-port=0", "about:blank")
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
}

async function stop(profile: string): Promise<void> {
  const browser = browsers.get(profile)!
  if (browser.exitCode === null && browser.signalCode === null) {
    browser.kill()
    await once(browser, "exit")
  }
}

export function chromiumFor(domain: string, address?: string): BrowserProvider {
  const options = [
    "--autoplay-policy=no-user-gesture-required",
    ...(process.env.TEST_HEADED ? [] : ["--headless=new", "--hide-scrollbars", "--mute-audio"]),
    ...(address ? [
      "--ignore-certificate-errors",
      `--host-resolver-rules=MAP ${domain} ${address}, MAP *.${domain} ${address}`
    ] : [])
  ]

  return {
    name: "chromium",
    acquire: async () => start(await mkdtemp(path.join(tmpdir(), "tests-chromium-")), ...options),
    async release({ id }) {
      await stop(id)
      await rm(id, { recursive: true, force: true, maxRetries: 5 })
    }
  }
}

export const signedInChromium: BrowserProvider = {
  name: "signed-in chromium",
  scope: "attempt",
  acquire: () => start(PROFILE),
  release: ({ id }) => stop(id)
}

export async function signInByHand(...urls: string[]): Promise<void> {
  const browser = open(PROFILE, ...urls)
  browser.stderr!.resume()
  await once(browser, "exit")
}

export function needsSignedInChromium(): { skip?: string } {
  return existsSync(PROFILE) ? {} : { skip: "needs the sign-ins of ./tests/run.sh logins" }
}
