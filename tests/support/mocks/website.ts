import { defineService } from "e2e"
import { address } from "../environment.ts"
import { listen, type Yielded } from "./http.ts"

interface PageState {
  text: string
  timeZone: string
}

function page(path: string): string {
  return `<title>${path}</title>
<body style="margin: 0; background: ${path.split("/").at(-1)}">
<form action="green">
<input name="text" autofocus style="display: block; width: 100%; height: 40vh; font-size: 40px">
</form>
<a href="green" style="display: block; height: 60vh"></a>
<div style="height: 100vh; background: blue"></div>
<script>
  const field = document.querySelector("input")
  field.value = new URLSearchParams(location.search).get("text")
  const report = () => fetch("", {
    method: "POST",
    body: JSON.stringify({ text: field.value, timeZone: Intl.DateTimeFormat().resolvedOptions().timeZone })
  })
  field.addEventListener("input", report)
  report()
</script>`
}

export function websiteService() {
  return defineService({
    async *start() {
      const visits: { path: string; from: string; cookie?: string }[] = []
      const states = new Map<string, PageState>()

      const server = await listen(address, ({ method, url, headers, body, from }, response) => {
        if (method === "POST") {
          states.set(url.pathname, JSON.parse(body.toString()))
          response.end()
        } else {
          visits.push({ path: url.pathname, from, cookie: headers.cookie })
          if (url.searchParams.has("sign-in")) {
            response.setHeader("set-cookie", `login=${url.searchParams.get("sign-in")}; Path=/; Max-Age=86400`)
          }
          response.writeHead(200, { "content-type": "text/html" }).end(page(url.pathname))
        }
      })

      yield {
        url: server.url,
        async visitors(path: string) {
          return visits.filter((visit) => visit.path === path).map(({ from }) => from)
        },
        async cookies(path: string) {
          return visits.findLast((visit) => visit.path === path)?.cookie ?? ""
        },
        async state(path: string) {
          return states.get(path)
        }
      }

      await server.close()
    }
  })
}

export type Website = Yielded<ReturnType<typeof websiteService>>
