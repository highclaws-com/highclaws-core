import { spawn } from "node:child_process"
import { once } from "node:events"
import { text } from "node:stream/consumers"
import { setTimeout } from "node:timers/promises"
import { credential } from "./credentials.ts"

function quoted(value: string): string {
  return `"${value.replace(/[\\"]/g, "\\$&")}"`
}

export function newAddress(tag: string): string {
  const [name, host] = credential("online.new_account.gmail_address").split("@")
  return `${name}+${tag}@${host}`
}

export function isNewAddress(email: string): boolean {
  const [prefix, host] = newAddress("e2e").split("@")
  return email.startsWith(prefix!) && email.endsWith(`@${host}`)
}

async function imap(server: string, request: string): Promise<string> {
  const address = credential("online.new_account.gmail_address")
  const password = credential("online.new_account.gmail_app_password")
  const curl = spawn("curl", ["--silent", "--show-error", "--max-time", "30", "--config", "-"])
  curl.stdin.end([
    `url = ${quoted(`${server}/INBOX${request}`)}`,
    `user = ${quoted(`${address}:${password}`)}`
  ].join("\n"))
  const [output, error, [code]] = await Promise.all([text(curl.stdout), text(curl.stderr), once(curl, "close")])
  if (code !== 0) throw new Error(`The mailbox did not answer: ${error}`)
  return output
}

export async function verificationCode(address: string, server = "imaps://imap.gmail.com"): Promise<string> {
  for (let seconds = 0; seconds < 90; seconds += 3) {
    const found = await imap(server, `?${encodeURIComponent(`TO "${address}"`)}`)
    const newest = found.match(/^\* SEARCH.*?(\d+)\s*$/m)?.[1]
    if (newest) {
      const subject = await imap(server, `;MAILINDEX=${newest};SECTION=HEADER.FIELDS%20(SUBJECT)`)
      const code = subject.match(/(\d{6}) is your verification code/)?.[1]
      if (code) return code
    }
    await setTimeout(3_000)
  }
  throw new Error(`No verification code arrived for ${address} in 90 seconds`)
}
