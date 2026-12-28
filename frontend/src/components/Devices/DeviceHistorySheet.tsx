import { useInfiniteQuery, useQuery } from "@tanstack/react-query"
import { AlertTriangle, Clock3, History, ShieldAlert } from "lucide-react"
import { useEffect, useMemo, useState } from "react"

import {
  type DeviceHistoryChangePublic,
  type DeviceHistoryEntrySummary,
  DeviceHistoryService,
} from "@/client"
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select"
import {
  Sheet,
  SheetContent,
  SheetDescription,
  SheetHeader,
  SheetTitle,
} from "@/components/ui/sheet"

const HISTORY_PAGE_SIZE = 25
const ALL_FIELDS = "all"

const FIELD_OPTIONS = [
  "device_code",
  "name",
  "model",
  "manufacturer",
  "location",
  "purchase_date",
  "commissioned_at",
  "notes",
  "status",
  "created_at",
  "responsible_user",
  "categories",
  "deletion_state.cycle_number",
  "deletion_state.reason_code",
  "deletion_state.reason_note",
  "deletion_state.deleted_at",
  "deletion_state.retention_expires_at",
  "deletion_state.version",
] as const

const OPERATION_LABELS: Record<string, string> = {
  migration_baseline: "Migration baseline",
  device_created: "Device created",
  device_updated: "Device updated",
  status_changed: "Status changed",
  device_soft_deleted: "Moved to recycle bin",
  device_restored: "Restored",
  deletion_reason_corrected: "Deletion reason corrected",
  deletion_retention_adjusted: "Retention adjusted",
}

interface HistoryFilters {
  occurredFrom: string
  occurredTo: string
  changedField: string
}

interface DeviceHistorySheetProps {
  deviceId: string
  deviceCode: string
  open: boolean
  onOpenChange: (open: boolean) => void
}

function toIsoTimestamp(value: string): string | undefined {
  return value ? new Date(value).toISOString() : undefined
}

function formatTimestamp(value: string): string {
  return `${new Intl.DateTimeFormat(undefined, {
    dateStyle: "medium",
    timeStyle: "medium",
    timeZone: "UTC",
  }).format(new Date(value))} UTC`
}

function formatValue(value: unknown): string {
  if (value === null || value === undefined) {
    return "null"
  }
  if (typeof value === "string") {
    return value
  }
  return JSON.stringify(value, null, 2)
}

export function historyEntryHasGap(
  entry: DeviceHistoryEntrySummary,
  newerEntry: DeviceHistoryEntrySummary | undefined,
): boolean {
  if (!newerEntry) {
    return false
  }
  return newerEntry.device_version_after - entry.device_version_after > 1
}

export function historyEntryLabel(entry: { operation_type: string }): string {
  return OPERATION_LABELS[entry.operation_type] ?? entry.operation_type
}

function ChangeCard({ change }: { change: DeviceHistoryChangePublic }) {
  return (
    <div className="rounded-md border p-3">
      <div className="mb-2 flex items-center justify-between gap-2">
        <span className="font-mono text-sm font-medium">
          {change.field_path}
        </span>
        <Badge variant="outline">{change.change_type}</Badge>
      </div>
      <div className="grid gap-2 sm:grid-cols-2">
        <div>
          <p className="mb-1 text-xs font-medium text-muted-foreground">
            Before
          </p>
          <pre className="overflow-auto rounded bg-muted/50 p-2 text-xs whitespace-pre-wrap">
            {formatValue(change.before_value)}
          </pre>
        </div>
        <div>
          <p className="mb-1 text-xs font-medium text-muted-foreground">
            After
          </p>
          <pre className="overflow-auto rounded bg-muted/50 p-2 text-xs whitespace-pre-wrap">
            {formatValue(change.after_value)}
          </pre>
        </div>
      </div>
    </div>
  )
}

export function DeviceHistorySheet({
  deviceId,
  deviceCode,
  open,
  onOpenChange,
}: DeviceHistorySheetProps) {
  const [filters, setFilters] = useState<HistoryFilters>({
    occurredFrom: "",
    occurredTo: "",
    changedField: ALL_FIELDS,
  })
  const [selectedEntryId, setSelectedEntryId] = useState<string | null>(null)

  useEffect(() => {
    if (!deviceId) {
      return
    }
    setSelectedEntryId(null)
    setFilters({ occurredFrom: "", occurredTo: "", changedField: ALL_FIELDS })
  }, [deviceId])

  const normalizedFilters = useMemo(
    () => ({
      occurred_from: toIsoTimestamp(filters.occurredFrom),
      occurred_to: toIsoTimestamp(filters.occurredTo),
      changed_field:
        filters.changedField === ALL_FIELDS ? undefined : filters.changedField,
    }),
    [filters],
  )

  const historyQuery = useInfiniteQuery({
    queryKey: ["device-history", deviceId, normalizedFilters],
    enabled: open,
    initialPageParam: null as string | null,
    queryFn: async ({ pageParam }) =>
      (
        await DeviceHistoryService.historyReadDeviceHistory({
          path: { device_id: deviceId },
          query: {
            limit: HISTORY_PAGE_SIZE,
            cursor: pageParam,
            ...normalizedFilters,
          },
        })
      ).data,
    getNextPageParam: (lastPage) => lastPage.next_cursor ?? undefined,
  })

  const entries = useMemo(
    () => historyQuery.data?.pages.flatMap((page) => page.data) ?? [],
    [historyQuery.data],
  )

  const detailQuery = useQuery({
    queryKey: ["device-history-detail", deviceId, selectedEntryId],
    enabled: open && selectedEntryId !== null,
    retry: false,
    queryFn: async () =>
      (
        await DeviceHistoryService.historyReadDeviceHistoryDetail({
          path: {
            device_id: deviceId,
            entry_id: selectedEntryId ?? "",
          },
        })
      ).data,
  })

  const filterChanged = (next: Partial<HistoryFilters>) => {
    setSelectedEntryId(null)
    setFilters((current) => ({ ...current, ...next }))
  }

  const detailError = detailQuery.error as {
    message?: string
    detail?: { code?: string; message?: string }
  } | null
  const integrityFailed =
    detailError?.detail?.code === "HISTORY_SNAPSHOT_INTEGRITY_ERROR" ||
    detailError?.message?.includes("HISTORY_SNAPSHOT_INTEGRITY_ERROR") === true

  return (
    <Sheet open={open} onOpenChange={onOpenChange}>
      <SheetContent className="w-full p-0 sm:max-w-5xl">
        <SheetHeader className="border-b pr-12">
          <SheetTitle className="flex items-center gap-2">
            <History className="size-5" />
            Device history
          </SheetTitle>
          <SheetDescription>
            Read-only history for{" "}
            <span className="font-mono">{deviceCode}</span>
          </SheetDescription>
        </SheetHeader>

        <div className="grid gap-3 border-b p-4 sm:grid-cols-3">
          <label htmlFor="history-occurred-from" className="grid gap-1 text-sm">
            <span className="font-medium">From (local time)</span>
            <Input
              id="history-occurred-from"
              type="datetime-local"
              value={filters.occurredFrom}
              onChange={(event) =>
                filterChanged({ occurredFrom: event.target.value })
              }
            />
          </label>
          <label htmlFor="history-occurred-to" className="grid gap-1 text-sm">
            <span className="font-medium">To (local time)</span>
            <Input
              id="history-occurred-to"
              type="datetime-local"
              value={filters.occurredTo}
              onChange={(event) =>
                filterChanged({ occurredTo: event.target.value })
              }
            />
          </label>
          <label htmlFor="history-changed-field" className="grid gap-1 text-sm">
            <span className="font-medium">Changed field</span>
            <Select
              value={filters.changedField}
              onValueChange={(value) => filterChanged({ changedField: value })}
            >
              <SelectTrigger id="history-changed-field">
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value={ALL_FIELDS}>All fields</SelectItem>
                {FIELD_OPTIONS.map((field) => (
                  <SelectItem key={field} value={field}>
                    {field}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          </label>
        </div>

        <div className="grid min-h-0 flex-1 md:grid-cols-[minmax(0,1fr)_minmax(0,1.15fr)]">
          <section className="min-h-0 overflow-y-auto border-b p-4 md:border-r md:border-b-0">
            {historyQuery.isPending ? (
              <div className="space-y-3">
                {[0, 1, 2].map((item) => (
                  <div
                    key={item}
                    className="h-24 animate-pulse rounded-md bg-muted"
                  />
                ))}
              </div>
            ) : historyQuery.isError ? (
              <Alert variant="destructive">
                <AlertTriangle />
                <AlertTitle>Unable to load history</AlertTitle>
                <AlertDescription>
                  {historyQuery.error instanceof Error
                    ? historyQuery.error.message
                    : "Check the filters and try again."}
                </AlertDescription>
              </Alert>
            ) : entries.length === 0 ? (
              <div className="flex flex-col items-center gap-2 py-12 text-center">
                <Clock3 className="size-8 text-muted-foreground" />
                <p className="font-medium">No history matches these filters</p>
                <p className="text-sm text-muted-foreground">
                  Adjust the time range or changed field.
                </p>
              </div>
            ) : (
              <div className="space-y-3">
                {entries.map((entry, index) => {
                  const gap = historyEntryHasGap(entry, entries[index - 1])
                  const isSelected = entry.entry_id === selectedEntryId
                  return (
                    <button
                      key={`${entry.entry_kind}-${entry.entry_id}`}
                      type="button"
                      className={`w-full rounded-md border p-3 text-left transition-colors hover:bg-muted/50 ${isSelected ? "border-primary bg-muted/50" : ""}`}
                      onClick={() => setSelectedEntryId(entry.entry_id)}
                    >
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="font-medium">
                          {historyEntryLabel(entry)}
                        </span>
                        <Badge
                          variant={
                            entry.operation_type === "migration_baseline"
                              ? "secondary"
                              : entry.entry_kind === "evidence"
                                ? "outline"
                                : "default"
                          }
                        >
                          {entry.operation_type === "migration_baseline"
                            ? "History baseline"
                            : entry.entry_kind === "evidence"
                              ? "Evidence only"
                              : "Full snapshot"}
                        </Badge>
                        <span className="text-xs text-muted-foreground">
                          v{entry.device_version_after}
                        </span>
                      </div>
                      <p className="mt-1 text-xs text-muted-foreground">
                        {formatTimestamp(entry.occurred_at)}
                      </p>
                      <p className="mt-1 text-sm">
                        {entry.actor.display_name}
                        {entry.reason ? ` · ${entry.reason}` : ""}
                      </p>
                      {entry.changed_fields?.length ? (
                        <p className="mt-2 text-xs text-muted-foreground">
                          Changed: {entry.changed_fields.join(", ")}
                        </p>
                      ) : null}
                      {entry.operation_type === "migration_baseline" ? (
                        <p className="mt-2 text-xs text-muted-foreground">
                          System history starts from this real migration
                          snapshot.
                        </p>
                      ) : null}
                      {entry.entry_kind === "evidence" ? (
                        <p className="mt-2 text-xs text-muted-foreground">
                          Original event evidence is preserved, but no complete
                          snapshot exists for this time.
                        </p>
                      ) : null}
                      {gap ? (
                        <p className="mt-2 flex items-center gap-1 text-xs text-amber-600 dark:text-amber-400">
                          <AlertTriangle className="size-3" />
                          Version gap before this entry
                        </p>
                      ) : null}
                    </button>
                  )
                })}
                {historyQuery.hasNextPage ? (
                  <Button
                    type="button"
                    variant="outline"
                    className="w-full"
                    disabled={historyQuery.isFetchingNextPage}
                    onClick={() => {
                      void historyQuery.fetchNextPage()
                    }}
                  >
                    {historyQuery.isFetchingNextPage
                      ? "Loading..."
                      : "Load more"}
                  </Button>
                ) : null}
              </div>
            )}
          </section>

          <section className="min-h-0 overflow-y-auto p-4">
            {selectedEntryId === null ? (
              <div className="flex h-full min-h-64 flex-col items-center justify-center gap-2 text-center">
                <History className="size-8 text-muted-foreground" />
                <p className="font-medium">Select an entry</p>
                <p className="text-sm text-muted-foreground">
                  Load the immutable snapshot, field changes, or original
                  evidence.
                </p>
              </div>
            ) : detailQuery.isPending ? (
              <div className="space-y-3">
                <div className="h-24 animate-pulse rounded-md bg-muted" />
                <div className="h-48 animate-pulse rounded-md bg-muted" />
              </div>
            ) : detailQuery.isError ? (
              <Alert variant="destructive">
                <ShieldAlert />
                <AlertTitle>
                  {integrityFailed
                    ? "Snapshot integrity check failed"
                    : "Unable to load history detail"}
                </AlertTitle>
                <AlertDescription>
                  {integrityFailed
                    ? "This revision cannot be displayed as valid history."
                    : detailError?.message || "Try selecting the entry again."}
                </AlertDescription>
              </Alert>
            ) : detailQuery.data?.entry_kind === "revision" ? (
              <div className="space-y-5">
                <div>
                  <h3 className="font-semibold">
                    {historyEntryLabel(detailQuery.data)}
                  </h3>
                  <p className="text-sm text-muted-foreground">
                    Revision {detailQuery.data.revision_number} · Snapshot
                    schema {detailQuery.data.snapshot_schema_version} · SHA-256
                    verified
                  </p>
                </div>
                <div className="space-y-3">
                  <h4 className="font-medium">Field changes</h4>
                  {detailQuery.data.changes.length ? (
                    detailQuery.data.changes.map((change) => (
                      <ChangeCard key={change.field_path} change={change} />
                    ))
                  ) : (
                    <p className="text-sm text-muted-foreground">
                      This operation created no field value changes.
                    </p>
                  )}
                </div>
                <details className="rounded-md border p-3">
                  <summary className="cursor-pointer font-medium">
                    Complete canonical snapshot
                  </summary>
                  <pre className="mt-3 overflow-auto rounded bg-muted/50 p-3 text-xs whitespace-pre-wrap">
                    {formatValue(detailQuery.data.snapshot)}
                  </pre>
                </details>
              </div>
            ) : detailQuery.data?.entry_kind === "evidence" ? (
              <div className="space-y-4">
                <div>
                  <h3 className="font-semibold">Original event evidence</h3>
                  <p className="text-sm text-muted-foreground">
                    No complete snapshot exists for this legacy event.
                  </p>
                </div>
                <pre className="overflow-auto rounded bg-muted/50 p-3 text-xs whitespace-pre-wrap">
                  {formatValue(detailQuery.data.evidence)}
                </pre>
              </div>
            ) : null}
          </section>
        </div>
      </SheetContent>
    </Sheet>
  )
}
