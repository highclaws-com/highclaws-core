import { test as base } from "e2e"
import { assistantsOf, type Assistants } from "./assistants.ts"
import { removeChats } from "./chats.ts"
import { needs } from "./credentials.ts"
import { domain, newAccount, token } from "./environment.ts"
import { filesOf, type Files } from "./files.ts"
import { signedIn } from "./test.ts"

export interface Sandbox {
  id: string
  name: string
  host: string
  url: string
}

export function needsMailbox(): { skip?: string } {
  return needs(
    "new_account.mail_domain", "new_account.imap_host", "new_account.imap_user", "new_account.imap_password"
  )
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

export const test = signedIn.extend<{
  assistants: Assistants
  chats: void
  files: Files
  sandbox: Sandbox
  worktree: string
}>({
  sandbox: async ({ api }, use) => {
    const { items } = await api("GET", "/provision/api/v1/provisions?show_deleted=false&limit=100&page=0")
    for (const { provision_id: id, name, node_id: host } of items) {
      const url = `https://${host}.${domain}`
      if (await api("GET", `${url}/mgr/api/v1/ready`).then(() => true, () => false)) {
        await use({ id, name, host, url })
        return
      }
    }
    base.skip(true, "needs an account with a Ready sandbox")
  },
  assistants: async ({ api, sandbox }, use) => {
    const assistants = assistantsOf(api, async () => sandbox.id)
    const before = await assistants.list()
    await use(assistants)
    if (JSON.stringify(await assistants.list()) !== JSON.stringify(before)) await assistants.save(before)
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
