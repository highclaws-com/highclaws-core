// Maintenance:
//   MODE   — "off": normal; "notice": inject NOTICE; "maintenance": show maintenance page.
//   NOTICE — complete, trusted banner HTML. Update both, deploy, then return MODE to "off".
const MODE = 'notice'
const NOTICE = 'This website will undergo maintenance soon.'

// The following are worker code, no need to change.
const NO_CACHE = {
  'Cache-Control': 'no-store, no-cache, must-revalidate',
  'Pragma': 'no-cache',
  'Expires': '0'
}
const MAINTENANCE_HEADERS = {
  ...NO_CACHE,
  'Content-Type': 'text/html; charset=utf-8',
  'Retry-After': '300'
}

export default {
  async fetch(request, env) {
    if (MODE === 'maintenance') {
      const cdn_prefix = env.NOTICE_CDN_PREFIX.replace(/\/$/, '')
      const page = await fetch(`${cdn_prefix}/index.html`)
      return new Response(request.method === 'HEAD' ? null : page.body, {
        status: 503,
        headers: MAINTENANCE_HEADERS
      })
    }

    const response = await fetch(request)
    if (MODE !== 'notice') return response
    if (!isHtmlPage(request, response)) return response

    const headers = new Headers(response.headers)
    for (const [name, value] of Object.entries(NO_CACHE)) headers.set(name, value)

    // HTMLRewriter changes the body size; let Cloudflare handle the new response length.
    headers.delete('Content-Length')

    return new HTMLRewriter()
      .on('body', {
        element(body) {
          body.prepend(`
            <div style="
              position: fixed;
              inset: 0 0 auto;
              z-index: 9999;
              padding: 10px 16px;
              background: #f5b942;
            ">
              ${NOTICE}
            </div>
          `, { html: true })
        }
      })
      .transform(new Response(response.body, {
        status: response.status,
        statusText: response.statusText,
        headers
      }))
  }
}

function isHtmlPage(request, response) {
  return request.method === 'GET' && response.headers.get('Content-Type')?.toLowerCase().includes('text/html')
}
