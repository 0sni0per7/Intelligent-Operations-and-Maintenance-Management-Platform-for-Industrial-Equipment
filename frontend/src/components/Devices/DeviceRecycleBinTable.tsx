import {
  keepPreviousData,
  useMutation,
  useQuery,
  useQueryClient,
} from "@tanstack/react-query"
import type { ColumnDef } from "@tanstack/react-table"
import {
  ArchiveRestore,
  EllipsisVertical,
  History,
  SlidersHorizontal,
} from "lucide-react"
import { useMemo, useRef, useState } from "react"

import {
  type BatchOperationResult,
  type BatchRestoreItem,
  type DeviceDeletionReason,
  DeviceRecycleBinService,
  type RecycleBinItemPublic,
} from "@/client"
import {
  DataTable,
  type DataTableFeatures,
} from "@/components/Common/DataTable"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Checkbox } from "@/components/ui/checkbox"
import {
  Dialog,
  DialogClose,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog"
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu"
import { Input } from "@/components/ui/input"
import { LoadingButton } from "@/components/ui/loading-button"
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select"
import useCustomToast from "@/hooks/useCustomToast"
import { handleError } from "@/utils"
import { DeviceHistorySheet } from "./DeviceHistorySheet"
import { newIdempotencyKey, toggleDeviceSelection } from "./deviceLifecycle"

const REASON_LABELS: Record<DeviceDeletionReason, string> = {
  scrapped: "Device scrapped",
  eliminated: "Device eliminated",
  deactivated: "Device deactivated",
  duplicate_entry: "Duplicate entry",
  data_error: "Device information error",
  other: "Other",
}

function formatDate(value: string): string {
  return new Intl.DateTimeFormat(undefined, {
    dateStyle: "medium",
    timeStyle: "short",
  }).format(new Date(value))
}

function getRecycleBinQueryOptions(skip: number, limit: number) {
  return {
    queryKey: ["device-recycle-bin", { skip, limit }],
    queryFn: async () =>
      (
        await DeviceRecycleBinService.recycleBinReadRecycleBin({
          query: { skip, limit },
        })
      ).data,
    placeholderData: keepPreviousData,
  }
}

interface RecycleBinActionsProps {
  item: RecycleBinItemPublic
}

function RecycleBinActions({ item }: RecycleBinActionsProps) {
  const [menuOpen, setMenuOpen] = useState(false)
  const [retentionOpen, setRetentionOpen] = useState(false)
  const [correctionOpen, setCorrectionOpen] = useState(false)
  const [historyOpen, setHistoryOpen] = useState(false)
  const queryClient = useQueryClient()
  const { showSuccessToast, showErrorToast } = useCustomToast()
  const [retentionExpiry, setRetentionExpiry] = useState(
    new Date(item.deletion_cycle.retention_expires_at)
      .toISOString()
      .slice(0, 16),
  )
  const [retentionReason, setRetentionReason] = useState("")
  const [correctedReason, setCorrectedReason] =
    useState<DeviceDeletionReason>("scrapped")
  const [correctionNote, setCorrectionNote] = useState("")
  const restoreKey = useRef<string | null>(null)
  const retentionKey = useRef<{ key: string; signature: string } | null>(null)
  const correctionKey = useRef<{ key: string; signature: string } | null>(null)

  const refresh = async () => {
    await Promise.all([
      queryClient.invalidateQueries({ queryKey: ["device-recycle-bin"] }),
      queryClient.invalidateQueries({ queryKey: ["devices"] }),
    ])
  }

  const restoreMutation = useMutation({
    mutationFn: () => {
      restoreKey.current ??= newIdempotencyKey()
      return DeviceRecycleBinService.recycleBinRestoreRecycledDevice({
        path: { device_id: item.device.id },
        body: {
          expected_version: item.deletion_cycle.device_version,
          idempotency_key: restoreKey.current,
        },
      })
    },
    onSuccess: () => {
      restoreKey.current = null
      showSuccessToast("Device restored")
      setMenuOpen(false)
    },
    onError: handleError.bind(showErrorToast),
    onSettled: refresh,
  })

  const retentionMutation = useMutation({
    mutationFn: () => {
      const signature = `${retentionExpiry}:${retentionReason.trim()}`
      if (retentionKey.current?.signature !== signature) {
        retentionKey.current = {
          key: newIdempotencyKey(),
          signature,
        }
      }
      return DeviceRecycleBinService.recycleBinUpdateRecycledDeviceRetention({
        path: { device_id: item.device.id },
        body: {
          retention_expires_at: new Date(retentionExpiry).toISOString(),
          change_reason: retentionReason.trim(),
          expected_version: item.deletion_cycle.device_version,
          idempotency_key: retentionKey.current.key,
        },
      })
    },
    onSuccess: () => {
      retentionKey.current = null
      showSuccessToast("Retention updated")
      setRetentionOpen(false)
    },
    onError: handleError.bind(showErrorToast),
    onSettled: refresh,
  })

  const correctionMutation = useMutation({
    mutationFn: () => {
      const signature = `${correctedReason}:${correctionNote.trim()}`
      if (correctionKey.current?.signature !== signature) {
        correctionKey.current = {
          key: newIdempotencyKey(),
          signature,
        }
      }
      return DeviceRecycleBinService.recycleBinCorrectRecycledDeviceReason({
        path: { device_id: item.device.id },
        body: {
          corrected_reason_code: correctedReason,
          correction_note: correctionNote.trim(),
          expected_version: item.deletion_cycle.device_version,
          idempotency_key: correctionKey.current.key,
        },
      })
    },
    onSuccess: () => {
      correctionKey.current = null
      showSuccessToast("Deletion reason corrected")
      setCorrectionOpen(false)
    },
    onError: handleError.bind(showErrorToast),
    onSettled: refresh,
  })

  return (
    <>
      <Dialog
        open={retentionOpen}
        onOpenChange={(open) => {
          setRetentionOpen(open)
          if (!open) {
            retentionKey.current = null
          }
        }}
      >
        <DialogContent className="sm:max-w-md">
          <DialogHeader>
            <DialogTitle>Adjust Retention</DialogTitle>
            <DialogDescription>
              This updates only the current deletion cycle expiry.
            </DialogDescription>
          </DialogHeader>
          <div className="grid gap-4 py-4">
            <Input
              type="datetime-local"
              value={retentionExpiry}
              onChange={(event) => setRetentionExpiry(event.target.value)}
            />
            <textarea
              value={retentionReason}
              onChange={(event) => setRetentionReason(event.target.value)}
              rows={3}
              placeholder="Reason for changing retention"
              className="border-input flex min-h-16 rounded-md border bg-transparent px-3 py-2 text-sm"
            />
          </div>
          <DialogFooter>
            <DialogClose asChild>
              <Button variant="outline">Cancel</Button>
            </DialogClose>
            <LoadingButton
              loading={retentionMutation.isPending}
              disabled={!retentionExpiry || !retentionReason.trim()}
              onClick={() => retentionMutation.mutate()}
            >
              Save
            </LoadingButton>
          </DialogFooter>
        </DialogContent>
      </Dialog>

      <Dialog
        open={correctionOpen}
        onOpenChange={(open) => {
          setCorrectionOpen(open)
          if (!open) {
            correctionKey.current = null
          }
        }}
      >
        <DialogContent className="sm:max-w-md">
          <DialogHeader>
            <DialogTitle>Correct Deletion Reason</DialogTitle>
            <DialogDescription>
              The original deletion event remains unchanged. A correction is
              appended with your reason.
            </DialogDescription>
          </DialogHeader>
          <div className="grid gap-4 py-4">
            <Select
              value={correctedReason}
              onValueChange={(value) =>
                setCorrectedReason(value as DeviceDeletionReason)
              }
            >
              <SelectTrigger>
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                {(Object.keys(REASON_LABELS) as DeviceDeletionReason[]).map(
                  (reason) => (
                    <SelectItem key={reason} value={reason}>
                      {REASON_LABELS[reason]}
                    </SelectItem>
                  ),
                )}
              </SelectContent>
            </Select>
            <textarea
              value={correctionNote}
              onChange={(event) => setCorrectionNote(event.target.value)}
              rows={3}
              placeholder="Correction note"
              className="border-input flex min-h-16 rounded-md border bg-transparent px-3 py-2 text-sm"
            />
          </div>
          <DialogFooter>
            <DialogClose asChild>
              <Button variant="outline">Cancel</Button>
            </DialogClose>
            <LoadingButton
              loading={correctionMutation.isPending}
              disabled={!correctionNote.trim()}
              onClick={() => correctionMutation.mutate()}
            >
              Save Correction
            </LoadingButton>
          </DialogFooter>
        </DialogContent>
      </Dialog>

      <DropdownMenu
        open={menuOpen}
        onOpenChange={(open) => {
          setMenuOpen(open)
          if (!open) {
            restoreKey.current = null
          }
        }}
      >
        <DropdownMenuTrigger asChild>
          <Button variant="ghost" size="icon" aria-label="Recycle bin actions">
            <EllipsisVertical />
          </Button>
        </DropdownMenuTrigger>
        <DropdownMenuContent align="end">
          <DropdownMenuItem
            onSelect={(event) => {
              event.preventDefault()
              setHistoryOpen(true)
              setMenuOpen(false)
            }}
          >
            <History />
            View History
          </DropdownMenuItem>
          <DropdownMenuItem
            disabled={restoreMutation.isPending}
            onSelect={(event) => {
              event.preventDefault()
              restoreMutation.mutate()
            }}
          >
            <ArchiveRestore />
            Restore Device
          </DropdownMenuItem>
          <DropdownMenuItem
            onSelect={(event) => {
              event.preventDefault()
              setRetentionOpen(true)
            }}
          >
            <SlidersHorizontal />
            Adjust Retention
          </DropdownMenuItem>
          <DropdownMenuItem
            onSelect={(event) => {
              event.preventDefault()
              setCorrectionOpen(true)
            }}
          >
            Correct Reason
          </DropdownMenuItem>
        </DropdownMenuContent>
      </DropdownMenu>
      <DeviceHistorySheet
        deviceId={item.device.id}
        deviceCode={item.device.device_code}
        open={historyOpen}
        onOpenChange={setHistoryOpen}
      />
    </>
  )
}

export function DeviceRecycleBinTable() {
  const [pageIndex, setPageIndex] = useState(0)
  const [pageSize, setPageSize] = useState(10)
  const [selectedIds, setSelectedIds] = useState<Set<string>>(new Set())
  const [batchResult, setBatchResult] = useState<BatchOperationResult | null>(
    null,
  )
  const [batchRestoreOpen, setBatchRestoreOpen] = useState(false)
  const [batchRestoreItems, setBatchRestoreItems] = useState<
    BatchRestoreItem[]
  >([])
  const queryClient = useQueryClient()
  const { showSuccessToast, showErrorToast } = useCustomToast()
  const query = useQuery(
    getRecycleBinQueryOptions(pageIndex * pageSize, pageSize),
  )
  const entries = query.data?.data ?? []

  const columns = useMemo<ColumnDef<DataTableFeatures, RecycleBinItemPublic>[]>(
    () => [
      {
        id: "select",
        header: ({ table }) => {
          const pageIds = table
            .getRowModel()
            .rows.map((row) => row.original.device.id)
          const selectedCount = pageIds.filter((id) =>
            selectedIds.has(id),
          ).length
          return (
            <Checkbox
              aria-label="Select all devices in recycle bin page"
              checked={
                selectedCount === pageIds.length
                  ? true
                  : selectedCount > 0
                    ? "indeterminate"
                    : false
              }
              onCheckedChange={(value) =>
                setSelectedIds((current) => {
                  const next = new Set(current)
                  for (const id of pageIds) {
                    if (value === true) next.add(id)
                    else next.delete(id)
                  }
                  return next
                })
              }
            />
          )
        },
        cell: ({ row }) => (
          <Checkbox
            aria-label={`Select ${row.original.device.device_code}`}
            checked={selectedIds.has(row.original.device.id)}
            onCheckedChange={(value) =>
              setSelectedIds((current) =>
                toggleDeviceSelection(
                  current,
                  row.original.device.id,
                  value === true,
                ),
              )
            }
          />
        ),
      },
      {
        accessorKey: "device.device_code",
        header: "Device code",
        cell: ({ row }) => (
          <span className="font-mono font-medium">
            {row.original.device.device_code}
          </span>
        ),
      },
      {
        accessorKey: "device.name",
        header: "Name",
      },
      {
        id: "deleted_at",
        header: "Deleted",
        cell: ({ row }) => formatDate(row.original.deletion_cycle.deleted_at),
      },
      {
        id: "reason",
        header: "Reason",
        cell: ({ row }) => (
          <Badge variant="secondary">
            {REASON_LABELS[row.original.deletion_cycle.reason_code]}
          </Badge>
        ),
      },
      {
        id: "retention",
        header: "Retention expires",
        cell: ({ row }) =>
          formatDate(row.original.deletion_cycle.retention_expires_at),
      },
      {
        id: "actions",
        header: () => <span className="sr-only">Actions</span>,
        cell: ({ row }) => (
          <div className="flex justify-end">
            <RecycleBinActions item={row.original} />
          </div>
        ),
      },
    ],
    [selectedIds],
  )

  const batchRestoreMutation = useMutation({
    mutationFn: () =>
      DeviceRecycleBinService.recycleBinBatchRestoreRecycledDevices({
        body: { items: batchRestoreItems },
      }),
    onSuccess: (response) => {
      setBatchResult(response.data)
      setBatchRestoreOpen(false)
      setBatchRestoreItems([])
      setSelectedIds(
        new Set(
          response.data.results
            .filter((result) => !result.success)
            .map((result) => result.device_id),
        ),
      )
      showSuccessToast(`${response.data.succeeded} devices restored`)
    },
    onError: handleError.bind(showErrorToast),
    onSettled: async () => {
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ["device-recycle-bin"] }),
        queryClient.invalidateQueries({ queryKey: ["devices"] }),
      ])
    },
  })

  return (
    <div className="flex flex-col gap-4">
      {selectedIds.size > 0 && (
        <div className="flex items-center justify-between rounded-md border bg-muted/20 p-3">
          <span className="text-sm text-muted-foreground">
            {selectedIds.size} selected
          </span>
          <Button
            size="sm"
            onClick={() => {
              setBatchRestoreItems(
                entries
                  .filter((entry) => selectedIds.has(entry.device.id))
                  .map((entry) => ({
                    device_id: entry.device.id,
                    expected_version: entry.deletion_cycle.device_version,
                    idempotency_key: newIdempotencyKey(),
                  })),
              )
              setBatchRestoreOpen(true)
            }}
          >
            <ArchiveRestore />
            Restore Selected
          </Button>
        </div>
      )}
      <Dialog open={batchRestoreOpen} onOpenChange={setBatchRestoreOpen}>
        <DialogContent className="sm:max-w-md">
          <DialogHeader>
            <DialogTitle>Restore Selected Devices?</DialogTitle>
            <DialogDescription>
              {batchRestoreItems.length} devices will be returned to the active
              device list. Each device is processed independently.
            </DialogDescription>
          </DialogHeader>
          <DialogFooter>
            <DialogClose asChild>
              <Button variant="outline">Cancel</Button>
            </DialogClose>
            <LoadingButton
              loading={batchRestoreMutation.isPending}
              onClick={() => batchRestoreMutation.mutate()}
            >
              Confirm Restore
            </LoadingButton>
          </DialogFooter>
        </DialogContent>
      </Dialog>
      {batchResult && (
        <div className="rounded-md border p-3 text-sm">
          {batchResult.results.map((result) => (
            <p key={result.device_id}>
              <span
                className={
                  result.success ? "text-green-600" : "text-destructive"
                }
              >
                {result.device_code ?? result.device_id}
              </span>
              : {result.message}
            </p>
          ))}
        </div>
      )}
      <DataTable
        columns={columns}
        data={entries}
        isFetching={query.isFetching}
        pagination={{
          pageIndex,
          pageSize,
          total: query.data?.count ?? 0,
          onPaginationChange: (next) => {
            setPageIndex(next.pageIndex)
            setPageSize(next.pageSize)
            setSelectedIds(new Set())
          },
        }}
      />
    </div>
  )
}
