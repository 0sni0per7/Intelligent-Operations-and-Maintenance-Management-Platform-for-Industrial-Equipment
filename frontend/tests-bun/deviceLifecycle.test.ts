import { describe, expect, test } from "bun:test"

import {
  allowedStatusTargets,
  isCaseSensitiveCodeMatch,
  isScrappedConfirmationRequired,
  isStatusReasonRequired,
  newIdempotencyKey,
  toggleDeviceSelection,
} from "@/components/Devices/deviceLifecycle"

describe("deviceLifecycle", () => {
  test("allows only the confirmed status targets", () => {
    expect(allowedStatusTargets("scrapped")).toEqual([])
    expect(allowedStatusTargets("retired")).toEqual([
      "out_of_service",
      "scrapped",
    ])
    expect(allowedStatusTargets("idle")).toEqual([
      "in_service",
      "maintenance",
      "out_of_service",
      "retired",
    ])
    expect(allowedStatusTargets("maintenance")).toContain("idle")
    expect(allowedStatusTargets("scrapped")).toHaveLength(0)
  })

  test("device-code comparison is case-sensitive", () => {
    expect(isCaseSensitiveCodeMatch("EQ-01", "EQ-01")).toBe(true)
    expect(isCaseSensitiveCodeMatch("eq-01", "EQ-01")).toBe(false)
  })

  test("idempotency keys are non-empty and unique", () => {
    const first = newIdempotencyKey()
    const second = newIdempotencyKey()

    expect(first.length).toBeGreaterThanOrEqual(8)
    expect(second.length).toBeGreaterThanOrEqual(8)
    expect(first).not.toBe(second)
  })

  test("device selection toggles without duplicating ids", () => {
    const selected = new Set(["device-1"])

    expect(toggleDeviceSelection(selected, "device-2", true)).toEqual(
      new Set(["device-1", "device-2"]),
    )
    expect(toggleDeviceSelection(selected, "device-1", false)).toEqual(
      new Set(),
    )
  })

  test("only scrapping requires irreversible confirmation", () => {
    expect(isScrappedConfirmationRequired("scrapped")).toBe(true)
    expect(isScrappedConfirmationRequired("retired")).toBe(false)
  })

  test("only non-idle targets require a reason", () => {
    expect(isStatusReasonRequired("idle")).toBe(false)
    expect(isStatusReasonRequired("maintenance")).toBe(true)
    expect(isStatusReasonRequired("scrapped")).toBe(true)
  })
})
