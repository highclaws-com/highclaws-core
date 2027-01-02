import { removeChats } from "./chats.ts"
import { needs } from "./credentials.ts"
import { domain, newAccount, sandboxId, token } from "./environment.ts"
import { filesOf, type Files } from "./files.ts"
import { signedIn } from "./test.ts"

export interface Sandbox {
  id: string
  name: string
  host: string
  url: string
}

export function needsMailbox(): { skip?: string } {
  if (!newAccount) return { skip: "needs --new-account" }
  return needs("online.new_account.gmail_address", "online.new_account.gmail_app_password")
}

export function needsAccount(): { skip?: string } {
  if (token) {
    return {}
  } else if (newAccount) {
    return { skip: needsMailbox().skip ?? "needs the account that the sign-up test creates" }
  } else {
    return needs("online.login_code")
  }
}

export function needsNewAccount(): { skip?: string } {
  return newAccount ? needsAccount() : { skip: "needs --new-account" }
}

export function needsSandbox(): { skip?: string } {
  if (!process.env.TEST_SANDBOX_FILE) return { skip: "skipped by --no-sandbox" }
  return needsAccount()
}

export const test = signedIn.extend<{
  chats: void
  files: Files
  sandbox: Sandbox
  worktree: string
}>({
  sandbox: async ({ api }, use) => {
    if (!sandboxId) throw new Error("This run has no test sandbox")
    const { name, node_id: host } = await api("GET", `/provision/api/v1/provision/${sandboxId}`)
    await use({ id: sandboxId, name, host, url: `https://${host}.${domain}` })
  },
  chats: async ({ id, sandbox }, use) => {
    await use()
    await removeChats(sandbox.url, [id])
  },
  files: async ({ api, sandbox }, use) => {
    await use(filesOf(api, sandbox.url))
  },
  worktree: async ({ api, id, sandbox }, use) => {
    await api("POST", `${sandbox.url}/mgr/api/v1/disk/${id}`)
    await use(id)
    await api("DELETE", `${sandbox.url}/mgr/api/v1/disk/${id}`)
  }
})
