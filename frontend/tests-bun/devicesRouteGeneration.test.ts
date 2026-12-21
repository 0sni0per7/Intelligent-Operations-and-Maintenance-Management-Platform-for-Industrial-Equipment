import { expect, test } from "bun:test"
import { readFileSync } from "node:fs"

test("generated route tree includes the devices route", () => {
  const routeTree = readFileSync(
    new URL("../src/routeTree.gen.ts", import.meta.url),
    "utf8",
  )

  expect(routeTree).toContain("'/devices'")
})
