import { execFileSync } from "node:child_process"
import { once } from "node:events"
import { mkdtempSync, readFileSync, rmSync } from "node:fs"
import { createServer, type Server } from "node:https"
import type { AddressInfo } from "node:net"
import { tmpdir } from "node:os"
import path from "node:path"

export async function startSite(domain: string): Promise<{ server: Server; port: number }> {
  const dir = mkdtempSync(path.join(tmpdir(), "tests-site-"))
  const [key, cert] = ["key.pem", "cert.pem"].map((name) => path.join(dir, name)) as [string, string]
  execFileSync("openssl", [
    "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "1",
    "-subj", `/CN=${domain}`, "-addext", `subjectAltName=DNS:${domain},DNS:*.${domain}`,
    "-keyout", key, "-out", cert
  ], { stdio: "ignore" })
  const server = createServer({ key: readFileSync(key), cert: readFileSync(cert) }, (request, response) => {
    response.setHeader("content-type", "text/html")
    response.end(`<title>Sample</title><h1>${request.headers.host}</h1><input aria-label="Token">`)
  })
  rmSync(dir, { recursive: true })
  server.listen(0, "127.0.0.1")
  await once(server, "listening")
  return { server, port: (server.address() as AddressInfo).port }
}
