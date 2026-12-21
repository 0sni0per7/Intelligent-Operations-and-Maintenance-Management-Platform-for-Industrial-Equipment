import { zodResolver } from "@hookform/resolvers/zod"
import { useMutation, useQueryClient } from "@tanstack/react-query"
import { ArchiveRestore } from "lucide-react"
import { useRef, useState } from "react"
import { useForm } from "react-hook-form"
import { z } from "zod"

import {
  type BatchOperationResult,
  type DeviceDeletionReason,
  type DevicePublic,
  DevicesService,
} from "@/client"
import { Button } from "@/components/ui/button"
import {
  Dialog,
  DialogClose,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
  DialogTrigger,
} from "@/components/ui/dialog"
import {
  Form,
  FormControl,
  FormField,
  FormItem,
  FormLabel,
  FormMessage,
} from "@/components/ui/form"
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
import { newIdempotencyKey } from "./deviceLifecycle"

const REASON_LABELS: Record<DeviceDeletionReason, string> = {
  scrapped: "Device scrapped",
  eliminated: "Device eliminated",
  deactivated: "Device deactivated",
  duplicate_entry: "Duplicate entry",
  data_error: "Device information error",
  other: "Other",
}

const batchSchema = z
  .object({
    reason_code: z.enum([
      "scrapped",
      "eliminated",
      "deactivated",
      "duplicate_entry",
      "data_error",
      "other",
    ]),
    reason_note: z.string().max(2000).optional(),
  })
  .superRefine((values, context) => {
    if (values.reason_code === "other" && !values.reason_note?.trim()) {
      context.addIssue({
        code: "custom",
        path: ["reason_note"],
        message: "A reason note is required when selecting Other.",
      })
    }
  })

type BatchFormValues = z.infer<typeof batchSchema>

interface DeviceBatchDeleteDialogProps {
  devices: DevicePublic[]
  selectedIds: ReadonlySet<string>
  onComplete: (result: BatchOperationResult) => void
}

export function DeviceBatchDeleteDialog({
  devices,
  selectedIds,
  onComplete,
}: DeviceBatchDeleteDialogProps) {
  const [isOpen, setIsOpen] = useState(false)
  const [results, setResults] = useState<BatchOperationResult | null>(null)
  const idempotencyKeys = useRef(
    new Map<string, { key: string; signature: string }>(),
  )
  const queryClient = useQueryClient()
  const { showSuccessToast, showErrorToast } = useCustomToast()
  const form = useForm<BatchFormValues>({
    resolver: zodResolver(batchSchema),
    defaultValues: {
      reason_code: "eliminated",
      reason_note: "",
    },
  })
  const selectedDevices = devices.filter((device) => selectedIds.has(device.id))

  const mutation = useMutation({
    mutationFn: (values: BatchFormValues) => {
      const reasonNote = values.reason_note?.trim() || null
      const signature = `${values.reason_code}:${reasonNote ?? ""}`
      return DevicesService.batchDeleteDevices({
        body: {
          items: selectedDevices.map((device) => {
            const existing = idempotencyKeys.current.get(device.id)
            const keyEntry =
              existing?.signature === signature
                ? existing
                : { key: newIdempotencyKey(), signature }
            idempotencyKeys.current.set(device.id, keyEntry)
            return {
              device_id: device.id,
              reason_code: values.reason_code,
              reason_note: reasonNote,
              expected_version: device.version,
              idempotency_key: keyEntry.key,
            }
          }),
        },
      })
    },
    onSuccess: (response) => {
      setResults(response.data)
      onComplete(response.data)
      showSuccessToast(
        `${response.data.succeeded} devices moved to the recycle bin`,
      )
      if (response.data.failed === 0) {
        setIsOpen(false)
      }
    },
    onError: handleError.bind(showErrorToast),
    onSettled: async () => {
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ["devices"] }),
        queryClient.invalidateQueries({ queryKey: ["device-recycle-bin"] }),
      ])
    },
  })

  return (
    <Dialog
      open={isOpen}
      onOpenChange={(open) => {
        setIsOpen(open)
        if (!open) {
          setResults(null)
          idempotencyKeys.current.clear()
        }
      }}
    >
      <DialogTrigger asChild>
        <Button variant="destructive" size="sm">
          <ArchiveRestore />
          Move Selected ({selectedDevices.length})
        </Button>
      </DialogTrigger>
      <DialogContent className="sm:max-w-lg">
        <Form {...form}>
          <form
            onSubmit={form.handleSubmit((values) => mutation.mutate(values))}
          >
            <DialogHeader>
              <DialogTitle>Move Selected Devices to Recycle Bin</DialogTitle>
              <DialogDescription>
                Each device is handled independently. Successful items remain
                deleted even if another item fails.
              </DialogDescription>
            </DialogHeader>
            <div className="grid gap-4 py-4">
              <FormField
                control={form.control}
                name="reason_code"
                render={({ field }) => (
                  <FormItem>
                    <FormLabel>Deletion reason *</FormLabel>
                    <Select value={field.value} onValueChange={field.onChange}>
                      <FormControl>
                        <SelectTrigger>
                          <SelectValue />
                        </SelectTrigger>
                      </FormControl>
                      <SelectContent>
                        {(
                          Object.keys(REASON_LABELS) as DeviceDeletionReason[]
                        ).map((reason) => (
                          <SelectItem key={reason} value={reason}>
                            {REASON_LABELS[reason]}
                          </SelectItem>
                        ))}
                      </SelectContent>
                    </Select>
                    <FormMessage />
                  </FormItem>
                )}
              />
              <FormField
                control={form.control}
                name="reason_note"
                render={({ field }) => (
                  <FormItem>
                    <FormLabel>Reason note</FormLabel>
                    <FormControl>
                      <textarea
                        {...field}
                        value={field.value ?? ""}
                        rows={3}
                        className="border-input focus-visible:border-ring focus-visible:ring-ring/50 dark:bg-input/30 flex min-h-16 w-full rounded-md border bg-transparent px-3 py-2 text-base shadow-xs outline-none focus-visible:ring-[3px] md:text-sm"
                      />
                    </FormControl>
                    <FormMessage />
                  </FormItem>
                )}
              />
              {results && (
                <div className="max-h-40 overflow-y-auto rounded-md border p-3 text-sm">
                  {results.results.map((result) => (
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
            </div>
            <DialogFooter>
              <DialogClose asChild>
                <Button type="button" variant="outline">
                  Cancel
                </Button>
              </DialogClose>
              <LoadingButton
                type="submit"
                variant="destructive"
                loading={mutation.isPending}
              >
                Move Selected
              </LoadingButton>
            </DialogFooter>
          </form>
        </Form>
      </DialogContent>
    </Dialog>
  )
}
