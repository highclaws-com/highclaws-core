import { expect, secrets } from "e2e"
import { credential, needs } from "../support/credentials.ts"
import { startConnection } from "../support/pages/connections.ts"
import { expectRealAnswers } from "../support/pages/conversation.ts"
import { test } from "../support/test.ts"

const KEY_PROVIDERS = {
  "openrouter": "OpenRouter",
  "opencode-go": "OpenCode Go",
  "opencode-zen": "OpenCode Zen",
  "commandcode": "Command Code",
  "nous": "Nous Research",
  "mimo-tokenplan": "Mimo (Token Plan)",
  "highclaws": "HighClaws",
  "custom-openai": "OpenAI-compatible"
}
const SIGN_IN_PROVIDERS = {
  "openai-codex": {
    label: "OpenAI Codex", auth_method: "oauth_codex", tokens: ["refresh_token", "id_token", "access_token"]
  },
  "xai-oauth": { label: "xAI Grok", auth_method: "oauth_xai", tokens: ["refresh_token", "access_token"] }
}
const options = { tags: ["alone"], timeout: 600_000 }

for (const [provider, label] of Object.entries(KEY_PROVIDERS)) {
  const settings = `models.${provider}`
  const entries = [`${settings}.api_key`, `${settings}.model_id`]
  if (provider === "custom-openai") entries.push(`${settings}.base_url`)

  test(`${label} answers through an assistant`, { ...options, ...needs(...entries) }, async ({
    api, app, assistants, browser, chats, connections, files, screen, worktree
  }) => {
    const model_id = credential(`${settings}.model_id`)

    await test.step("connect it with its key", async () => {
      const dialog = await startConnection({ app, screen }, "Models", label)
      if (provider === "custom-openai") {
        await dialog.getByLabel("Base URL").fill(credential(`${settings}.base_url`))
      }
      await dialog.getByLabel("API Token").fill(secrets.get(`${settings}.api_key`))
      await dialog.getByLabel("Default Model ID").fill(model_id)
      await dialog.getByRole("button", "Test Connection").tap()
      await dialog.getByRole("button", "Connect").tap({ timeout: 60_000 })
      await expect(dialog).toBeHidden()
    })

    const { items } = await api("GET", "/connectors/api/v1/models")
    const saved = items.find((item: { provider: string }) => item.provider === provider)
    const [agent, ...others] = await assistants.list()
    await assistants.save([{ ...agent!, model_rid: saved.id, model_id }, ...others])
    await expectRealAnswers({ app, browser, screen }, { files, worktree })
  })
}

for (const [provider, { label, auth_method, tokens }] of Object.entries(SIGN_IN_PROVIDERS)) {
  const settings = `models.${provider}`

  test(`${label} answers through an assistant`, {
    ...options, ...needs(...[...tokens, "model_id"].map((name) => `${settings}.${name}`))
  }, async ({
    api, app, assistants, browser, chats, connections, files, id, screen, worktree
  }) => {
    const model_id = credential(`${settings}.model_id`)
    const key = Object.fromEntries(tokens.map((name) => [name, credential(`${settings}.${name}`)]))
    const { id: model_rid } = await api("POST", "/connectors/api/v1/models", {
      name: id, provider, auth_method, model_id, key
    })
    const [agent, ...others] = await assistants.list()
    await assistants.save([{ ...agent!, model_rid, model_id }, ...others])
    await expectRealAnswers({ app, browser, screen }, { files, worktree })
  })
}
