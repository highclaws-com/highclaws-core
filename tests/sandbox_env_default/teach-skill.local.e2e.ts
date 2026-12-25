import { expect } from "e2e"
import { openHome, sendFromHome, talkTo } from "../support/pages/home.ts"
import { test } from "../support/test.ts"

test("Teach a skill", { tags: ["alone"] }, async ({ ai, app, assistants, browser, id, screen }) => {
  const name = `Buddy-${id}`
  const skill = `day-trip-plan-${id}`
  const content = `---
name: ${skill}
description: Plan a day trip to a city.
---

Start with a morning stop, then a cheap lunch.
`
  await assistants.add(name)
  await ai.script(id, [
    { tool: "skill_manage", arguments: { operations: [{ action: "create", name: skill, content }] } },
    { text: "I saved the skill." }
  ])
  await ai.script(`${id}-2`, [
    { tool: "skill_view", arguments: { name: skill } },
    { text: "Your plan for Lisbon is ready." }
  ])
  await ai.script(`${id}-3`, [
    {
      tool: "skill_manage",
      arguments: { operations: [{ action: "patch", name: skill, old_string: "cheap lunch", new_string: "river walk" }] }
    },
    { tool: "skill_view", arguments: { name: skill } },
    { text: "I changed the skill." }
  ])

  await test.step("save a skill from chat", async () => {
    await openHome({ app, screen })
    await talkTo({ browser, screen }, name)
    await sendFromHome({ screen }, `Save how I plan day trips [${id}]`)
    await expect(screen.getByText("I saved the skill.")).toBeVisible()
  })

  await test.step("use it in a new chat", async () => {
    await screen.getByRole("button", /New chat/).tap()
    await sendFromHome({ screen }, `Plan a day trip to Lisbon [${id}-2]`)
    await expect(screen.getByText("Your plan for Lisbon is ready.")).toBeVisible()
    const requests = await ai.requests(`${id}-2`)
    expect(requests[0]!.messages[0]!.content).toContain(skill)
    expect(requests.at(-1)!.messages.at(-1)!.content).toContain("Start with a morning stop")
  })

  await test.step("refine it", async () => {
    await sendFromHome({ screen }, `Plan a river walk instead of the lunch [${id}-3]`)
    await expect(screen.getByText("I changed the skill.")).toBeVisible()
    expect((await ai.requests(`${id}-3`)).at(-1)!.messages.at(-1)!.content).toContain("then a river walk")
  })
})
