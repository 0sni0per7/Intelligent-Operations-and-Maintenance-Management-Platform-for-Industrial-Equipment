import type { DeviceStatus } from "@/client"

export const DEVICE_FILTER_ALL = "all" as const

export type DeviceStatusFilter = DeviceStatus | typeof DEVICE_FILTER_ALL

export const DEVICE_STATUS_LABELS = {
  in_service: "In service",
  idle: "Idle",
  maintenance: "Maintenance",
  out_of_service: "Out of service",
  retired: "Retired",
  scrapped: "Scrapped",
} satisfies Record<DeviceStatus, string>

export const DEVICE_STATUS_OPTIONS = (
  Object.keys(DEVICE_STATUS_LABELS) as DeviceStatus[]
).map((value) => ({
  label: DEVICE_STATUS_LABELS[value],
  value,
}))

const DEVICE_STATUS_SET = new Set<string>(Object.keys(DEVICE_STATUS_LABELS))

export function isDeviceStatus(value: unknown): value is DeviceStatus {
  return typeof value === "string" && DEVICE_STATUS_SET.has(value)
}
