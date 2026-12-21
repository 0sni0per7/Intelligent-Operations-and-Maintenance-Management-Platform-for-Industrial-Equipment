import { keepPreviousData, useQuery } from "@tanstack/react-query"
import { createFileRoute } from "@tanstack/react-router"
import { Boxes, FilterX, RefreshCw, TriangleAlert } from "lucide-react"
import { useEffect, useMemo, useReducer, useState } from "react"

import {
  DeviceCategoriesService,
  type DeviceCategoryPublic,
  DevicesService,
  type devicesReadDevicesData,
} from "@/client"
import { DataTable } from "@/components/Common/DataTable"
import { getDeviceColumns } from "@/components/Devices/columns"
import { DeviceBatchDeleteDialog } from "@/components/Devices/DeviceBatchDeleteDialog"
import { DeviceCreateDialog } from "@/components/Devices/DeviceCreateDialog"
import { DeviceFilters } from "@/components/Devices/DeviceFilters"
import { toggleDeviceSelection } from "@/components/Devices/deviceLifecycle"
import {
  DEVICE_FILTER_ALL,
  type DeviceStatusFilter,
} from "@/components/Devices/deviceOptions"
import PendingDevices from "@/components/Pending/PendingDevices"
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert"
import { Button } from "@/components/ui/button"
import useAuth from "@/hooks/useAuth"

const DEVICE_CATEGORY_PAGE_SIZE = 100
export const DEVICE_CODE_DEBOUNCE_MS = 300

export type DeviceListQueryParams = NonNullable<devicesReadDevicesData["query"]>

export interface DeviceListState {
  pageIndex: number
  pageSize: number
  status: DeviceStatusFilter
  categoryId: string
  deviceCodeInput: string
  appliedDeviceCode: string
}

export type DeviceListAction =
  | { type: "statusChanged"; status: DeviceStatusFilter }
  | { type: "categoryChanged"; categoryId: string }
  | { type: "deviceCodeInputChanged"; deviceCode: string }
  | { type: "deviceCodeCommitted"; deviceCode: string }
  | { type: "paginationChanged"; pageIndex: number; pageSize: number }
  | { type: "pageIndexChanged"; pageIndex: number }
  | { type: "filtersCleared" }

export const initialDeviceListState: DeviceListState = {
  pageIndex: 0,
  pageSize: 10,
  status: DEVICE_FILTER_ALL,
  categoryId: DEVICE_FILTER_ALL,
  deviceCodeInput: "",
  appliedDeviceCode: "",
}

export function deviceListReducer(
  state: DeviceListState,
  action: DeviceListAction,
): DeviceListState {
  switch (action.type) {
    case "statusChanged":
      if (state.status === action.status) {
        return state
      }
      return {
        ...state,
        pageIndex: 0,
        status: action.status,
      }
    case "categoryChanged":
      if (state.categoryId === action.categoryId) {
        return state
      }
      return {
        ...state,
        categoryId: action.categoryId,
        pageIndex: 0,
      }
    case "deviceCodeInputChanged":
      if (state.deviceCodeInput === action.deviceCode) {
        return state
      }
      return {
        ...state,
        deviceCodeInput: action.deviceCode,
      }
    case "deviceCodeCommitted": {
      const appliedDeviceCode = action.deviceCode.trim()
      if (state.appliedDeviceCode === appliedDeviceCode) {
        return state
      }
      return {
        ...state,
        appliedDeviceCode,
        pageIndex: 0,
      }
    }
    case "paginationChanged": {
      const pageIndex =
        action.pageSize === state.pageSize ? action.pageIndex : 0
      if (state.pageIndex === pageIndex && state.pageSize === action.pageSize) {
        return state
      }
      return {
        ...state,
        pageIndex,
        pageSize: action.pageSize,
      }
    }
    case "pageIndexChanged":
      if (state.pageIndex === action.pageIndex) {
        return state
      }
      return {
        ...state,
        pageIndex: Math.max(0, action.pageIndex),
      }
    case "filtersCleared":
      if (
        state.status === DEVICE_FILTER_ALL &&
        state.categoryId === DEVICE_FILTER_ALL &&
        state.deviceCodeInput === "" &&
        state.appliedDeviceCode === ""
      ) {
        return state
      }
      return {
        ...initialDeviceListState,
        pageSize: state.pageSize,
      }
  }
}

export function buildDeviceListQueryParams(
  state: DeviceListState,
): DeviceListQueryParams {
  const deviceCode = state.appliedDeviceCode.trim()

  return {
    skip: state.pageIndex * state.pageSize,
    limit: state.pageSize,
    ...(state.status === DEVICE_FILTER_ALL ? {} : { status: state.status }),
    ...(state.categoryId === DEVICE_FILTER_ALL
      ? {}
      : { category_id: state.categoryId }),
    ...(deviceCode ? { device_code: deviceCode } : {}),
  }
}

function getDeviceListQueryKey(params: DeviceListQueryParams) {
  return ["devices", "list", params] as const
}

export const DEVICE_CATEGORIES_QUERY_KEY = ["device-categories", "all"] as const

export async function readAllDeviceCategories(): Promise<
  DeviceCategoryPublic[]
> {
  const categories: DeviceCategoryPublic[] = []
  let skip = 0

  while (true) {
    const response =
      await DeviceCategoriesService.categoriesReadDeviceCategories({
        query: {
          skip,
          limit: DEVICE_CATEGORY_PAGE_SIZE,
        },
      })
    const page = response.data
    categories.push(...page.data)

    const nextSkip = skip + page.data.length
    if (page.data.length === 0 || nextSkip >= page.count) {
      return categories
    }

    skip = nextSkip
  }
}

export function getDeviceListQueryOptions(params: DeviceListQueryParams) {
  return {
    queryKey: getDeviceListQueryKey(params),
    queryFn: async () =>
      (await DevicesService.readDevices({ query: params })).data,
    placeholderData: keepPreviousData,
  }
}

export function getDeviceCategoriesQueryOptions() {
  return {
    queryKey: DEVICE_CATEGORIES_QUERY_KEY,
    queryFn: readAllDeviceCategories,
  }
}

export const Route = createFileRoute("/_layout/devices")({
  component: Devices,
  head: () => ({
    meta: [
      {
        title: "Devices - FastAPI Template",
      },
    ],
  }),
})

function DeviceLoadError({
  isRetrying,
  onRetry,
}: {
  isRetrying: boolean
  onRetry: () => void
}) {
  return (
    <Alert variant="destructive">
      <TriangleAlert />
      <AlertTitle>Unable to load devices</AlertTitle>
      <AlertDescription className="flex flex-col items-start gap-3">
        <p>Check your connection and try again.</p>
        <Button
          type="button"
          variant="outline"
          size="sm"
          onClick={onRetry}
          disabled={isRetrying}
        >
          <RefreshCw
            className={isRetrying ? "animate-spin" : undefined}
            aria-hidden="true"
          />
          {isRetrying ? "Retrying..." : "Retry"}
        </Button>
      </AlertDescription>
    </Alert>
  )
}

function DeviceEmptyState({
  hasActiveFilters,
  onClearFilters,
}: {
  hasActiveFilters: boolean
  onClearFilters: () => void
}) {
  const Icon = hasActiveFilters ? FilterX : Boxes

  return (
    <div className="flex flex-col items-center justify-center py-12 text-center">
      <div className="mb-4 rounded-full bg-muted p-4">
        <Icon className="size-8 text-muted-foreground" />
      </div>
      <h3 className="text-lg font-semibold">
        {hasActiveFilters ? "No matching devices" : "No devices yet"}
      </h3>
      <p className="mt-1 text-muted-foreground">
        {hasActiveFilters
          ? "No devices match the current filters."
          : "There are no devices available."}
      </p>
      {hasActiveFilters && (
        <Button
          type="button"
          variant="outline"
          size="sm"
          className="mt-4"
          onClick={onClearFilters}
        >
          Clear filters
        </Button>
      )}
    </div>
  )
}

function Devices() {
  const { user: currentUser } = useAuth()
  const [state, dispatch] = useReducer(
    deviceListReducer,
    initialDeviceListState,
  )
  const [selectedDeviceIds, setSelectedDeviceIds] = useState<Set<string>>(
    new Set(),
  )

  useEffect(() => {
    const timeoutId = window.setTimeout(() => {
      dispatch({
        type: "deviceCodeCommitted",
        deviceCode: state.deviceCodeInput,
      })
    }, DEVICE_CODE_DEBOUNCE_MS)

    return () => window.clearTimeout(timeoutId)
  }, [state.deviceCodeInput])

  const queryParams = useMemo(() => buildDeviceListQueryParams(state), [state])
  const devicesQuery = useQuery(getDeviceListQueryOptions(queryParams))
  const categoriesQuery = useQuery(getDeviceCategoriesQueryOptions())
  const columns = useMemo(
    () =>
      getDeviceColumns(currentUser, {
        selectedIds: selectedDeviceIds,
        onToggleDevice: (deviceId, selected) =>
          setSelectedDeviceIds((current) =>
            toggleDeviceSelection(current, deviceId, selected),
          ),
        onTogglePage: (deviceIds, selected) =>
          setSelectedDeviceIds((current) => {
            const next = new Set(current)
            for (const deviceId of deviceIds) {
              if (selected) {
                next.add(deviceId)
              } else {
                next.delete(deviceId)
              }
            }
            return next
          }),
      }),
    [currentUser, selectedDeviceIds],
  )

  useEffect(() => {
    setSelectedDeviceIds(new Set())
  }, [])

  const devices = devicesQuery.data
  const totalDevices = devices?.count

  useEffect(() => {
    if (totalDevices === undefined) {
      return
    }

    const lastPageIndex = Math.max(
      0,
      Math.ceil(totalDevices / state.pageSize) - 1,
    )
    if (state.pageIndex > lastPageIndex) {
      dispatch({ type: "pageIndexChanged", pageIndex: lastPageIndex })
    }
  }, [state.pageIndex, state.pageSize, totalDevices])

  const hasActiveFilters =
    state.status !== DEVICE_FILTER_ALL ||
    state.categoryId !== DEVICE_FILTER_ALL ||
    state.appliedDeviceCode !== ""

  const commitPendingDeviceCode = () => {
    dispatch({
      type: "deviceCodeCommitted",
      deviceCode: state.deviceCodeInput,
    })
  }

  const retryDevices = () => {
    void devicesQuery.refetch()
  }

  return (
    <div className="flex flex-col gap-6">
      <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">Devices</h1>
          <p className="text-muted-foreground">Manage industrial equipment</p>
        </div>
        {currentUser?.is_superuser === true && <DeviceCreateDialog />}
      </div>

      <DeviceFilters
        status={state.status}
        category={state.categoryId}
        deviceCode={state.deviceCodeInput}
        categories={categoriesQuery.data}
        categoriesLoading={categoriesQuery.isPending}
        categoriesError={categoriesQuery.isError}
        onStatusChange={(status) => {
          commitPendingDeviceCode()
          dispatch({ type: "statusChanged", status })
        }}
        onCategoryChange={(categoryId) => {
          commitPendingDeviceCode()
          dispatch({ type: "categoryChanged", categoryId })
        }}
        onDeviceCodeChange={(deviceCode) =>
          dispatch({ type: "deviceCodeInputChanged", deviceCode })
        }
      />

      {currentUser?.is_superuser === true &&
        devices &&
        selectedDeviceIds.size > 0 && (
          <div className="flex items-center justify-between rounded-md border bg-muted/20 p-3">
            <span className="text-sm text-muted-foreground">
              {selectedDeviceIds.size} selected
            </span>
            <DeviceBatchDeleteDialog
              devices={devices.data}
              selectedIds={selectedDeviceIds}
              onComplete={(result) =>
                setSelectedDeviceIds(
                  new Set(
                    result.results
                      .filter((item) => !item.success)
                      .map((item) => item.device_id),
                  ),
                )
              }
            />
          </div>
        )}

      <div className="flex flex-col gap-4">
        {devicesQuery.isError && devices && (
          <DeviceLoadError
            isRetrying={devicesQuery.isFetching}
            onRetry={retryDevices}
          />
        )}

        {devicesQuery.isPending ? (
          <PendingDevices />
        ) : devicesQuery.isError && !devices ? (
          <DeviceLoadError
            isRetrying={devicesQuery.isFetching}
            onRetry={retryDevices}
          />
        ) : devices && devices.data.length === 0 ? (
          <DeviceEmptyState
            hasActiveFilters={hasActiveFilters}
            onClearFilters={() => dispatch({ type: "filtersCleared" })}
          />
        ) : devices ? (
          <DataTable
            columns={columns}
            data={devices.data}
            isFetching={devicesQuery.isFetching}
            pagination={{
              pageIndex: state.pageIndex,
              pageSize: state.pageSize,
              total: devices.count,
              onPaginationChange: (next) =>
                dispatch({
                  type: "paginationChanged",
                  pageIndex: next.pageIndex,
                  pageSize: next.pageSize,
                }),
            }}
          />
        ) : null}
      </div>
    </div>
  )
}
