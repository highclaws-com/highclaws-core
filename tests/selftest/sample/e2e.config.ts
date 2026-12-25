import { defineConfig } from "e2e"
import { list } from "e2e/reporters"
import { web } from "@e2e-dev/web"
import { chromiumFor } from "../../support/browser.ts"
import { secretValues } from "../../support/credentials.ts"
import { progress } from "../../support/progress.ts"

const [domain, port] = process.env.TEST_SAMPLE_SITE!.split(":") as [string, string]

export default defineConfig({
  projectId: "sample",
  tests: "*/*.e2e.ts",
  workers: 3,
  assertionTimeout: 1_000,
  reporters: [process.stdout.isTTY ? list() : progress()],
  secrets: secretValues,
  targets: [{
    engine: web({ browser: chromiumFor(domain, `127.0.0.1:${port}`) }),
    app: { url: `https://${domain}` }
  }]
})
