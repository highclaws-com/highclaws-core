import { Resolver } from "node:dns/promises"
import { setTimeout } from "node:timers/promises"
import { inSandbox } from "./containers.ts"

const ADDRESS = /https:\/\/[\w-]+\.trycloudflare\.com/

export function untilTunnel(log: string): string {
  return `timeout 60 sh -c 'until grep -q "Registered tunnel connection" ${log}; do sleep 1; done; cat ${log}'`
}

export function tunnelAddress(output: string): string {
  const address = output.match(ADDRESS)?.[0]
  if (!address) throw new Error(`No tunnel address in: ${output}`)
  return address
}

export async function tunnelReachable(address: string): Promise<void> {
  const resolver = new Resolver()
  resolver.setServers(["1.1.1.1"])
  for (let seconds = 0; seconds < 120; seconds++) {
    const addresses = await resolver.resolve4(new URL(address).hostname).catch(() => [])
    if (addresses.length > 0) return
    await setTimeout(1_000)
  }
  throw new Error(`${address} has no DNS record after 120 seconds`)
}

export async function openTunnel(target: string, name: string): Promise<string> {
  const log = `/tmp/${name}.tunnel`
  await inSandbox("sandbox_env", "sh", "-c", `setsid cloudflared tunnel --url ${target} > ${log} 2>&1 &`)
  try {
    const address = tunnelAddress(await inSandbox("sandbox_env", "sh", "-c", untilTunnel(log)))
    await tunnelReachable(address)
    return address
  } finally {
    await inSandbox("sandbox_env", "rm", log)
  }
}

export async function closeTunnel(target: string): Promise<void> {
  await inSandbox("sandbox_env", "pkill", "-f", `cloudflared tunnel --url ${target}`)
}
