import assert from "node:assert/strict"
import { test } from "node:test"
import { oneTimeCode } from "../support/one-time-code.ts"

test("one-time codes match the examples of RFC 6238", () => {
  const key = "gezd gnbv gy3t qojq gezd gnbv gy3t qojq"
  assert.equal(oneTimeCode(key, 59_000), "287082")
  assert.equal(oneTimeCode(key, 1_111_111_109_000), "081804")
  assert.equal(oneTimeCode(key, 2_000_000_000_000), "279037")
})
