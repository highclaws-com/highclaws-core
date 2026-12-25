import { once } from "node:events"
import { createServer, type IncomingMessage, type ServerResponse } from "node:http"
import type { AddressInfo } from "node:net"
import { buffer } from "node:stream/consumers"

export type Handler = (
  request: { method: string; url: URL; headers: IncomingMessage["headers"]; body: Buffer; from: string },
  response: ServerResponse
) => void | Promise<void>

export async function listen(address: string, handle: Handler) {
  const server = createServer(async (request, response) => {
    try {
      await handle({
        method: request.method!,
        url: new URL(request.url!, `http://${request.headers.host}`),
        headers: request.headers,
        body: await buffer(request),
        from: request.socket.remoteAddress!
      }, response)
    } catch (error) {
      response.writeHead(500).end(String(error))
    }
  })
  server.listen(0, address)
  await once(server, "listening")
  return {
    url: `http://${address}:${(server.address() as AddressInfo).port}`,
    async close() {
      server.closeAllConnections()
      server.close()
      await once(server, "close")
    }
  }
}

export function sendJson(response: ServerResponse, value: unknown, status = 200): void {
  response.writeHead(status, { "content-type": "application/json" }).end(JSON.stringify(value))
}

export type Yielded<Service> =
  Service extends { start(...args: any[]): AsyncGenerator<infer Value> } ? Value : never
