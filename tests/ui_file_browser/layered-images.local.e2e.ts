import { readFile } from "node:fs/promises"
import { expect } from "e2e"
import { entry, openFolder } from "../support/pages/files.ts"
import { test } from "../support/test.ts"

const EDITOR = `<p>Waiting for a file</p><script>
  addEventListener("message", ({ data }) => {
    const start = new TextDecoder().decode(data.slice(0, 4))
    document.querySelector("p").textContent = "Received " + data.byteLength + " bytes of " + start
  })
</script>`

test("Open a layered image in the image editor", async ({ app, browser, files, worktree }) => {
  const image = await readFile("fixtures/layers.psd")
  await files.write(`/${worktree}/layers.psd`, image)
  await browser.route("https://www.photopea.com/", (route) =>
    route.fulfill({ contentType: "text/html", body: EDITOR }))

  await test.step("open the image and find it loaded in the editor", async () => {
    await openFolder({ app }, worktree)
    await entry({ browser }, "layers.psd").doubleTap()
    await expect(browser.frameLocator("iframe[src*=photopea]").getByText(`Received ${image.length} bytes of 8BPS`))
      .toBeVisible()
  })
})
