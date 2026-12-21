import { describe, expect, test } from "bun:test"

import { resolvePaginationUpdater } from "../src/components/Common/DataTable"

describe("resolvePaginationUpdater", () => {
  const current = { pageIndex: 1, pageSize: 10 }

  test("returns a pagination value unchanged", () => {
    const next = { pageIndex: 2, pageSize: 25 }

    expect(resolvePaginationUpdater(current, next)).toEqual(next)
  })

  test("resolves an updater function against the current pagination", () => {
    const next = resolvePaginationUpdater(current, (previous) => ({
      ...previous,
      pageIndex: previous.pageIndex + 1,
    }))

    expect(next).toEqual({ pageIndex: 2, pageSize: 10 })
  })
})
