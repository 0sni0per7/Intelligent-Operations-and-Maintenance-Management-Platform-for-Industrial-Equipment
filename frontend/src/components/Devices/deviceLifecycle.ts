import type { DeviceStatus } from "@/client"

const STATUS_TARGETS = {
  idle: ["in_service", "maintenance", "out_of_service", "retired"],
  in_service: ["idle", "maintenance", "out_of_service", "retired"],
  maintenance: ["idle", "in_service", "out_of_service", "retired"],
  out_of_service: ["idle", "in_service", "maintenance", "retired"],
  retired: ["out_of_service", "scrapped"],
  scrapped: [],
} satisfies Record<DeviceStatus, DeviceStatus[]>

export function allowedStatusTargets(current: DeviceStatus): DeviceStatus[] {
  return [...STATUS_TARGETS[current]]
}

export function newIdempotencyKey(): string {
  if (typeof globalThis.crypto?.randomUUID === "function") {
    return globalThis.crypto.randomUUID()
  }

  const bytes = new Uint8Array(16)
  globalThis.crypto.getRandomValues(bytes)
  return Array.from(bytes, (value) => value.toString(16).padStart(2, "0")).join(
    "",
  )
}

export function isCaseSensitiveCodeMatch(
  entered: string,
  stored: string,
): boolean {
  return entered === stored
}

export function toggleDeviceSelection(
  selected: ReadonlySet<string>,
  deviceId: string,
  isSelected: boolean,
): Set<string> {
  const next = new Set(selected)
  if (isSelected) {
    next.add(deviceId)
  } else {
    next.delete(deviceId)
  }
  return next
}

export function isScrappedConfirmationRequired(entity: DeviceStatus): boolean {
  return entity === "scrapped"
}

export function isStatusReasonRequired(target: DeviceStatus): boolean {
  return target !== "idle"
}
