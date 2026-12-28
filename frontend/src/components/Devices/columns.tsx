import type { ColumnDef } from "@tanstack/react-table"

import type { DevicePublic, UserPublic } from "@/client"
import type { DataTableFeatures } from "@/components/Common/DataTable"
import {
  DEVICE_STATUS_LABELS,
  isDeviceStatus,
} from "@/components/Devices/deviceOptions"
import { Badge } from "@/components/ui/badge"
import { Checkbox } from "@/components/ui/checkbox"
import { DeviceActionsMenu } from "./DeviceActionsMenu"

export function DeviceStatusBadge({
  status,
}: {
  status: DevicePublic["status"]
}) {
  if (!isDeviceStatus(status)) {
    return <Badge variant="outline">Unknown</Badge>
  }

  const variant =
    status === "in_service"
      ? "default"
      : status === "out_of_service"
        ? "destructive"
        : status === "maintenance"
          ? "outline"
          : "secondary"

  return <Badge variant={variant}>{DEVICE_STATUS_LABELS[status]}</Badge>
}

export function DeviceCategories({
  categories,
}: {
  categories: DevicePublic["categories"]
}) {
  if (!categories?.length) {
    return (
      <span className="text-sm italic text-muted-foreground">
        Uncategorized
      </span>
    )
  }

  return (
    <div className="flex flex-wrap gap-1">
      {categories.map((category) => (
        <Badge key={category.id} variant="secondary">
          {category.name || "Unnamed category"}
        </Badge>
      ))}
    </div>
  )
}

const baseColumns: ColumnDef<DataTableFeatures, DevicePublic>[] = [
  {
    accessorKey: "device_code",
    header: "Device code",
    cell: ({ row }) => (
      <span className="font-mono font-medium">{row.original.device_code}</span>
    ),
  },
  {
    accessorKey: "name",
    header: "Name",
    cell: ({ row }) => <span className="font-medium">{row.original.name}</span>,
  },
  {
    accessorKey: "status",
    header: "Status",
    cell: ({ row }) => <DeviceStatusBadge status={row.original.status} />,
  },
  {
    accessorKey: "categories",
    header: "Categories",
    cell: ({ row }) => (
      <DeviceCategories categories={row.original.categories} />
    ),
  },
]

function getActionsColumn(
  canManage: boolean,
): ColumnDef<DataTableFeatures, DevicePublic> {
  return {
    id: "actions",
    header: () => <span className="sr-only">Actions</span>,
    cell: ({ row }) => (
      <div className="flex justify-end">
        <DeviceActionsMenu device={row.original} canManage={canManage} />
      </div>
    ),
  }
}

interface DeviceSelectionControls {
  selectedIds: ReadonlySet<string>
  onToggleDevice: (deviceId: string, selected: boolean) => void
  onTogglePage: (deviceIds: string[], selected: boolean) => void
}

function getSelectionColumn({
  selectedIds,
  onToggleDevice,
  onTogglePage,
}: DeviceSelectionControls): ColumnDef<DataTableFeatures, DevicePublic> {
  return {
    id: "select",
    header: ({ table }) => {
      const pageIds = table
        .getRowModel()
        .rows.map((row) => String(row.original.id))
      const selectedOnPage = pageIds.filter((id) => selectedIds.has(id)).length
      const checked =
        pageIds.length > 0 && selectedOnPage === pageIds.length
          ? true
          : selectedOnPage > 0
            ? "indeterminate"
            : false

      return (
        <Checkbox
          checked={checked}
          aria-label="Select all devices on this page"
          onCheckedChange={(value) => onTogglePage(pageIds, value === true)}
        />
      )
    },
    cell: ({ row }) => (
      <Checkbox
        checked={selectedIds.has(row.original.id)}
        aria-label={`Select device ${row.original.device_code}`}
        onCheckedChange={(value) =>
          onToggleDevice(row.original.id, value === true)
        }
      />
    ),
  }
}

export function getDeviceColumns(
  currentUser: UserPublic | null | undefined,
  selection?: DeviceSelectionControls,
): ColumnDef<DataTableFeatures, DevicePublic>[] {
  if (!currentUser) {
    return baseColumns
  }

  const canManage = currentUser.is_superuser === true
  return [
    ...(canManage && selection ? [getSelectionColumn(selection)] : []),
    ...baseColumns,
    getActionsColumn(canManage),
  ]
}
