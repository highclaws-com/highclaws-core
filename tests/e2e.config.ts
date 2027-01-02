import { web } from "@e2e-dev/web"
import { defineConfig } from "e2e"
import { list } from "e2e/reporters"
import { agentModel, needsAgent } from "./support/agent.ts"
import { chromiumFor, signedInChromium } from "./support/browser.ts"
import { secretValues } from "./support/credentials.ts"
import { address, domain, local, nodeId, siteUrl, token } from "./support/environment.ts"
import { aiService } from "./support/mocks/ai.ts"
import { telegramService } from "./support/mocks/telegram.ts"
import { websiteService } from "./support/mocks/website.ts"
import { progress } from "./support/progress.ts"
import { searchIndexService } from "./support/search-index.ts"

export default defineConfig({
  projectId: "product",
  tests: local ? "*/*.local.e2e.ts" : "*/*.online.e2e.ts",
  timeout: 120_000,
  actionTimeout: 15_000,
  assertionTimeout: 15_000,
  workers: 3,
  reporters: [process.stdout.isTTY ? list() : progress()],
  secrets: { ...secretValues, ...(token && { token }) },
  agents: { default: needsAgent().skip ? undefined : { model: agentModel() } },
  services: nodeId ? {
    ai: aiService(), searchIndex: searchIndexService(), telegram: telegramService(), website: websiteService()
  } : {},
  targets: [{
    engine: web(process.env.TEST_SIGNED_IN
      ? { browser: signedInChromium }
      : { browser: chromiumFor(domain, address), locale: "en-US" }),
    app: { url: siteUrl, permissions: { "clipboard-read": "grant", "clipboard-write": "grant" } }
  }]
})
