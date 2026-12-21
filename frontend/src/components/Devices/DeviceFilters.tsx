import { Search } from "lucide-react"

import type { DeviceCategoryPublic } from "@/client"
import {
  DEVICE_FILTER_ALL,
  DEVICE_STATUS_OPTIONS,
  type DeviceStatusFilter,
  isDeviceStatus,
} from "@/components/Devices/deviceOptions"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import {
  Select,
  SelectContent,
  SelectGroup,
  SelectItem,
  SelectLabel,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select"

export interface DeviceFiltersProps {
  status: DeviceStatusFilter
  category: string
  deviceCode: string
  categories?: DeviceCategoryPublic[]
  categoriesLoading?: boolean
  categoriesError?: boolean
  onStatusChange: (status: DeviceStatusFilter) => void
  onCategoryChange: (category: string) => void
  onDeviceCodeChange: (deviceCode: string) => void
}

export function DeviceFilters({
  status,
  category,
  deviceCode,
  categories,
  categoriesLoading = false,
  categoriesError = false,
  onStatusChange,
  onCategoryChange,
  onDeviceCodeChange,
}: DeviceFiltersProps) {
  const categoryStateMessage = categoriesLoading
    ? "Loading categories..."
    : categoriesError
      ? "Categories could not be loaded."
      : !categories?.length
        ? "No categories available."
        : null

  return (
    <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
      <div className="grid gap-2">
        <Label htmlFor="device-status-filter">Status</Label>
        <Select
          value={status}
          onValueChange={(value) => {
            if (value === DEVICE_FILTER_ALL || isDeviceStatus(value)) {
              onStatusChange(value)
            }
          }}
        >
          <SelectTrigger
            id="device-status-filter"
            className="w-full"
            aria-label="Filter devices by status"
          >
            <SelectValue placeholder="All statuses" />
          </SelectTrigger>
          <SelectContent>
            <SelectItem value={DEVICE_FILTER_ALL}>All statuses</SelectItem>
            {DEVICE_STATUS_OPTIONS.map((option) => (
              <SelectItem key={option.value} value={option.value}>
                {option.label}
              </SelectItem>
            ))}
          </SelectContent>
        </Select>
      </div>

      <div className="grid gap-2">
        <Label htmlFor="device-category-filter">Category</Label>
        <Select value={category} onValueChange={onCategoryChange}>
          <SelectTrigger
            id="device-category-filter"
            className="w-full"
            aria-label="Filter devices by category"
            aria-busy={categoriesLoading || undefined}
          >
            <SelectValue placeholder="All categories" />
          </SelectTrigger>
          <SelectContent>
            <SelectGroup>
              <SelectItem value={DEVICE_FILTER_ALL}>All categories</SelectItem>
              {categoryStateMessage ? (
                <SelectLabel>{categoryStateMessage}</SelectLabel>
              ) : (
                categories?.map((categoryOption) => (
                  <SelectItem key={categoryOption.id} value={categoryOption.id}>
                    {categoryOption.name}
                  </SelectItem>
                ))
              )}
            </SelectGroup>
          </SelectContent>
        </Select>
      </div>

      <div className="grid gap-2">
        <Label htmlFor="device-code-filter">Device code</Label>
        <div className="relative">
          <Search
            className="pointer-events-none absolute left-3 top-1/2 size-4 -translate-y-1/2 text-muted-foreground"
            aria-hidden="true"
          />
          <Input
            id="device-code-filter"
            type="search"
            value={deviceCode}
            onChange={(event) => onDeviceCodeChange(event.target.value)}
            placeholder="Filter by device code"
            autoComplete="off"
            spellCheck={false}
            className="pl-9"
          />
        </div>
      </div>
    </div>
  )
}

export default DeviceFilters
