import { zodResolver } from "@hookform/resolvers/zod"
import { useMutation, useQueryClient } from "@tanstack/react-query"
import { ArchiveRestore } from "lucide-react"
import { useState } from "react"
import { useForm } from "react-hook-form"
import { z } from "zod"

import {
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
} from "@/components/ui/dialog"
import { DropdownMenuItem } from "@/components/ui/dropdown-menu"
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

const deleteSchema = z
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

type DeleteFormValues = z.infer<typeof deleteSchema>

interface DeviceDeleteDialogProps {
  device: DevicePublic
  onSuccess: () => void
}

export function DeviceDeleteDialog({
  device,
  onSuccess,
}: DeviceDeleteDialogProps) {
  const [isOpen, setIsOpen] = useState(false)
  const [idempotencyKey, setIdempotencyKey] = useState("")
  const queryClient = useQueryClient()
  const { showSuccessToast, showErrorToast } = useCustomToast()
  const form = useForm<DeleteFormValues>({
    resolver: zodResolver(deleteSchema),
    defaultValues: {
      reason_code: "data_error",
      reason_note: "",
    },
  })

  const mutation = useMutation({
    mutationFn: (values: DeleteFormValues) =>
      DevicesService.deleteDevice({
        path: { device_id: device.id },
        body: {
          reason_code: values.reason_code,
          reason_note: values.reason_note?.trim() || null,
          expected_version: device.version,
          idempotency_key: idempotencyKey,
        },
      }),
    onSuccess: () => {
      showSuccessToast("Device moved to the recycle bin")
      setIsOpen(false)
      onSuccess()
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
    <Dialog open={isOpen} onOpenChange={setIsOpen}>
      <DropdownMenuItem
        variant="destructive"
        onSelect={(event) => event.preventDefault()}
        onClick={() => {
          setIdempotencyKey(newIdempotencyKey())
          form.reset({ reason_code: "data_error", reason_note: "" })
          setIsOpen(true)
        }}
      >
        <ArchiveRestore />
        Move to Recycle Bin
      </DropdownMenuItem>
      <DialogContent className="sm:max-w-md">
        <Form {...form}>
          <form
            onSubmit={form.handleSubmit((values) => mutation.mutate(values))}
          >
            <DialogHeader>
              <DialogTitle>Move Device to Recycle Bin</DialogTitle>
              <DialogDescription>
                The device remains stored for the configured retention period.
                Its code stays reserved until permanent deletion.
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
                    <FormLabel>
                      Reason note
                      {form.watch("reason_code") === "other" ? " *" : ""}
                    </FormLabel>
                    <FormControl>
                      <textarea
                        {...field}
                        value={field.value ?? ""}
                        rows={3}
                        className="border-input placeholder:text-muted-foreground focus-visible:border-ring focus-visible:ring-ring/50 dark:bg-input/30 flex min-h-16 w-full rounded-md border bg-transparent px-3 py-2 text-base shadow-xs outline-none focus-visible:ring-[3px] md:text-sm"
                      />
                    </FormControl>
                    <FormMessage />
                  </FormItem>
                )}
              />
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
                Move to Recycle Bin
              </LoadingButton>
            </DialogFooter>
          </form>
        </Form>
      </DialogContent>
    </Dialog>
  )
}
