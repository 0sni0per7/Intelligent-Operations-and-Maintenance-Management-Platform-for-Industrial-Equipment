import { describe, expect, test } from "bun:test"

import type { DeviceHistoryEntrySummary } from "@/client"
import {
  historyEntryHasGap,
  historyEntryLabel,
} from "@/components/Devices/DeviceHistorySheet"

function entry(version: number): DeviceHistoryEntrySummary {
  return {
    entry_id: crypto.randomUUID(),
    entry_kind: "revision",
    has_full_snapshot: true,
    occurred_at: "2026-12-25T06:00:00Z",
    operation_type: "device_updated",
    device_version_after: version,
    actor: {
      actor_type: "user",
      actor_id: crypto.randomUUID(),
      display_name: "User",
    },
  }
}

describe("device history presentation", () => {
  test("detects version gaps in newest-first history", () => {
    expect(historyEntryHasGap(entry(2), entry(4))).toBe(true)
    expect(historyEntryHasGap(entry(3), entry(4))).toBe(false)
    expect(historyEntryHasGap(entry(4), undefined)).toBe(false)
  })

  test("uses readable operation labels and preserves unknown codes", () => {
    expect(historyEntryLabel(entry(1))).toBe("Device updated")
    expect(historyEntryLabel({ operation_type: "future_operation" })).toBe(
      "future_operation",
    )
  })
})
