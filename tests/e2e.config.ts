import { web } from "@e2e-dev/web"
import { defineConfig } from "e2e"
import { list } from "e2e/reporters"
import { chromiumFor } from "./support/browser.ts"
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
  services: nodeId ? {
    ai: aiService(), searchIndex: searchIndexService(), telegram: telegramService(), website: websiteService()
  } : {},
  targets: [{
    engine: web({ locale: "en-US", ...(address && { browser: chromiumFor(domain, address) }) }),
    app: { url: siteUrl, permissions: { "clipboard-read": "grant", "clipboard-write": "grant" } }
  }]
})
