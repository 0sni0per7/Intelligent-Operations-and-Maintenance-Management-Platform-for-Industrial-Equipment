import { zodResolver } from "@hookform/resolvers/zod"
import { useMutation, useQueryClient } from "@tanstack/react-query"
import { ArrowRightLeft } from "lucide-react"
import { useState } from "react"
import { useForm } from "react-hook-form"
import { z } from "zod"

import { type DevicePublic, type DeviceStatus, DevicesService } from "@/client"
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
import {
  allowedStatusTargets,
  isScrappedConfirmationRequired,
  isStatusReasonRequired,
  newIdempotencyKey,
} from "./deviceLifecycle"
import { DEVICE_STATUS_LABELS } from "./deviceOptions"

const statusSchema = z
  .object({
    target_status: z.enum([
      "in_service",
      "idle",
      "maintenance",
      "out_of_service",
      "retired",
      "scrapped",
    ]),
    reason: z.string().trim().max(1000),
    confirm_scrapped: z.boolean(),
  })
  .superRefine((values, context) => {
    if (isStatusReasonRequired(values.target_status) && !values.reason) {
      context.addIssue({
        code: "custom",
        path: ["reason"],
        message: "A reason is required",
      })
    }
  })

type StatusFormValues = z.infer<typeof statusSchema>

interface DeviceStatusDialogProps {
  device: DevicePublic
  onSuccess: () => void
}

export function DeviceStatusDialog({
  device,
  onSuccess,
}: DeviceStatusDialogProps) {
  const targets = allowedStatusTargets(device.status)
  const [isOpen, setIsOpen] = useState(false)
  const [idempotencyKey, setIdempotencyKey] = useState("")
  const queryClient = useQueryClient()
  const { showSuccessToast, showErrorToast } = useCustomToast()
  const form = useForm<StatusFormValues>({
    resolver: zodResolver(statusSchema),
    defaultValues: {
      target_status: (targets[0] ?? device.status) as DeviceStatus,
      reason: "",
      confirm_scrapped: false,
    },
  })
  const targetStatus = form.watch("target_status")
  const reasonRequired = isStatusReasonRequired(targetStatus)

  const mutation = useMutation({
    mutationFn: (values: StatusFormValues) =>
      DevicesService.transitionStatus({
        path: { device_id: device.id },
        body: {
          target_status: values.target_status,
          reason: values.reason.trim(),
          expected_version: device.version,
          idempotency_key: idempotencyKey,
        },
      }),
    onSuccess: () => {
      showSuccessToast("Device status updated")
      setIsOpen(false)
      onSuccess()
    },
    onError: handleError.bind(showErrorToast),
    onSettled: async () => {
      await queryClient.invalidateQueries({ queryKey: ["devices"] })
    },
  })

  if (targets.length === 0) {
    return null
  }

  const scrappedSelected = isScrappedConfirmationRequired(targetStatus)

  return (
    <Dialog open={isOpen} onOpenChange={setIsOpen}>
      <DropdownMenuItem
        onSelect={(event) => event.preventDefault()}
        onClick={() => {
          setIdempotencyKey(newIdempotencyKey())
          form.reset({
            target_status: targets[0] as DeviceStatus,
            reason: "",
            confirm_scrapped: false,
          })
          setIsOpen(true)
        }}
      >
        <ArrowRightLeft />
        Change Status
      </DropdownMenuItem>
      <DialogContent className="sm:max-w-md">
        <Form {...form}>
          <form
            onSubmit={form.handleSubmit((values) => {
              if (
                values.target_status === "scrapped" &&
                !values.confirm_scrapped
              ) {
                form.setError("confirm_scrapped", {
                  message: "Confirm that scrapping is irreversible.",
                })
                return
              }
              mutation.mutate(values)
            })}
          >
            <DialogHeader>
              <DialogTitle>Change Device Status</DialogTitle>
              <DialogDescription>
                Only transitions allowed by the device lifecycle matrix are
                available.
              </DialogDescription>
            </DialogHeader>
            <div className="grid gap-4 py-4">
              <FormField
                control={form.control}
                name="target_status"
                render={({ field }) => (
                  <FormItem>
                    <FormLabel>Target status *</FormLabel>
                    <Select value={field.value} onValueChange={field.onChange}>
                      <FormControl>
                        <SelectTrigger>
                          <SelectValue />
                        </SelectTrigger>
                      </FormControl>
                      <SelectContent>
                        {targets.map((target) => (
                          <SelectItem key={target} value={target}>
                            {DEVICE_STATUS_LABELS[target]}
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
                name="reason"
                render={({ field }) => (
                  <FormItem>
                    <FormLabel>Reason{reasonRequired ? " *" : ""}</FormLabel>
                    <FormControl>
                      <textarea
                        {...field}
                        rows={3}
                        className="border-input placeholder:text-muted-foreground focus-visible:border-ring focus-visible:ring-ring/50 dark:bg-input/30 flex min-h-16 w-full rounded-md border bg-transparent px-3 py-2 text-base shadow-xs outline-none focus-visible:ring-[3px] md:text-sm"
                      />
                    </FormControl>
                    <FormMessage />
                  </FormItem>
                )}
              />
              {scrappedSelected && (
                <div className="rounded-md border border-destructive/50 bg-destructive/10 p-3">
                  <p className="text-sm font-medium text-destructive">
                    Scrapping is irreversible.
                  </p>
                  <FormField
                    control={form.control}
                    name="confirm_scrapped"
                    render={({ field }) => (
                      <FormItem className="mt-2 flex flex-row items-center gap-2">
                        <FormControl>
                          <Checkbox
                            checked={field.value}
                            onCheckedChange={(checked) =>
                              field.onChange(checked === true)
                            }
                          />
                        </FormControl>
                        <FormLabel className="font-normal">
                          I confirm the device is being scrapped.
                        </FormLabel>
                        <FormMessage />
                      </FormItem>
                    )}
                  />
                </div>
              )}
            </div>
            <DialogFooter>
              <DialogClose asChild>
                <Button type="button" variant="outline">
                  Cancel
                </Button>
              </DialogClose>
              <LoadingButton type="submit" loading={mutation.isPending}>
                Update Status
              </LoadingButton>
            </DialogFooter>
          </form>
        </Form>
      </DialogContent>
    </Dialog>
  )
}
