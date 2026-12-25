import { once } from "node:events"
import { createServer, type AddressInfo, type Socket } from "node:net"

const WIDTH = 320
const HEIGHT = 200
const NAME = "Test computer"

function reader(socket: Socket) {
  const chunks = socket[Symbol.asyncIterator]()
  let waiting = Buffer.alloc(0)
  return async (length: number): Promise<Buffer> => {
    while (waiting.length < length) {
      const { value, done } = await chunks.next()
      if (done) throw new Error("The viewer hung up")
      waiting = Buffer.concat([waiting, value])
    }
    const piece = waiting.subarray(0, length)
    waiting = waiting.subarray(length)
    return piece
  }
}

export async function shareDesktop(address: string) {
  const typed: string[] = []
  const clicks: { x: number; y: number }[] = []
  const viewers = new Set<Socket>()

  async function show(socket: Socket): Promise<void> {
    const read = reader(socket)
    socket.write("RFB 003.008\n")
    await read(12)
    socket.write(Buffer.from([1, 1]))
    await read(1)
    socket.write(Buffer.alloc(4))
    await read(1)
    let format = Buffer.from([32, 24, 0, 1, 0, 255, 0, 255, 0, 255, 16, 8, 0, 0, 0, 0])
    const size = Buffer.alloc(4)
    size.writeUInt16BE(WIDTH, 0)
    size.writeUInt16BE(HEIGHT, 2)
    socket.write(Buffer.concat([size, format, Buffer.from([0, 0, 0, NAME.length]), Buffer.from(NAME)]))

    while (true) {
      const [message] = await read(1)
      if (message === 0) {
        format = Buffer.from((await read(19)).subarray(3))
      } else if (message === 2) {
        await read(4 * (await read(3)).readUInt16BE(1))
      } else if (message === 3) {
        const [onlyChanges] = await read(9)
        if (!onlyChanges) {
          const pixel = Buffer.alloc(4)
          if (format[2]) pixel.writeUInt32BE((255 << format[10]!) >>> 0)
          else pixel.writeUInt32LE((255 << format[10]!) >>> 0)
          socket.write(Buffer.concat([
            Buffer.from([0, 0, 0, 1, 0, 0, 0, 0]), size, Buffer.alloc(4), Buffer.alloc(WIDTH * HEIGHT * 4, pixel)
          ]))
        }
      } else if (message === 4) {
        const key = await read(7)
        if (key[0]) typed.push(String.fromCodePoint(key.readUInt32BE(3)))
      } else if (message === 5) {
        const pointer = await read(5)
        if (pointer[0]) clicks.push({ x: pointer.readUInt16BE(1), y: pointer.readUInt16BE(3) })
      } else if (message === 6) {
        await read((await read(7)).readUInt32BE(3))
      } else {
        throw new Error(`The viewer sent an unknown message of type ${message}`)
      }
    }
  }

  const server = createServer((socket) => {
    viewers.add(socket)
    show(socket).catch(() => socket.destroy())
  })
  server.listen(0, address)
  await once(server, "listening")
  return {
    port: (server.address() as AddressInfo).port,
    typed,
    clicks,
    async close() {
      for (const viewer of viewers) viewer.destroy()
      server.close()
      await once(server, "close")
    }
  }
}
