import assert from "node:assert/strict"
import { once } from "node:events"
import { createServer, type AddressInfo } from "node:net"
import { after, test } from "node:test"
import { credentialsFile } from "./files.ts"

const PASSWORD = 'pa"ss\\word 1'
const mails = [
  { to: "other@mail.test", subject: "111111 is your verification code" },
  { to: "e2e-1@mail.test", subject: "Welcome" }
]

const mailbox = createServer((socket) => {
  socket.write("* OK ready\r\n")
  socket.on("data", (data) => {
    for (const request of data.toString().split("\r\n").filter(Boolean)) {
      const [tag, command, ...rest] = request.split(" ")
      const argument = rest.join(" ")
      let result = "OK done"
      if (command === "LOGIN" && argument !== `tester ${JSON.stringify(PASSWORD)}`) result = "NO wrong password"
      if (command === "SEARCH") {
        const found = mails.flatMap(({ to }, index) => argument === `TO "${to}"` ? [index + 1] : [])
        socket.write(`* SEARCH ${found.join(" ")}\r\n`)
      }
      if (command === "FETCH") {
        const header = `Subject: ${mails[Number(rest[0]) - 1]!.subject}\r\n\r\n`
        socket.write(`* ${rest[0]} FETCH (BODY[HEADER.FIELDS (SUBJECT)] {${header.length}}\r\n${header})\r\n`)
      }
      socket.write(`${tag} ${result}\r\n`)
    }
  })
})

after(() => mailbox.close())

test("waits for the code of the right address", async () => {
  mailbox.listen(0, "127.0.0.1")
  await once(mailbox, "listening")
  process.env.TEST_CREDENTIALS_FILE = credentialsFile(JSON.stringify({
    new_account: {
      mail_domain: "mail.test",
      imap_host: `imap://127.0.0.1:${(mailbox.address() as AddressInfo).port}`,
      imap_user: "tester",
      imap_password: PASSWORD
    }
  }))
  const { verificationCode } = await import("../support/mail.ts")
  setTimeout(() => mails.push({ to: "e2e-1@mail.test", subject: "222222 is your verification code" }), 1_000)
  assert.equal(await verificationCode("e2e-1@mail.test"), "222222")
})
