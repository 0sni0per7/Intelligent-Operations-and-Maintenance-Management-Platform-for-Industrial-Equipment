import { zodResolver } from "@hookform/resolvers/zod"
import { useMutation, useQueryClient } from "@tanstack/react-query"
import { Pencil } from "lucide-react"
import { useState } from "react"
import { useForm } from "react-hook-form"

import { type DevicePublic, DevicesService, type DeviceUpdate } from "@/client"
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
import { Form } from "@/components/ui/form"
import { LoadingButton } from "@/components/ui/loading-button"
import useCustomToast from "@/hooks/useCustomToast"
import { handleError } from "@/utils"
import { DeviceFormFields } from "./DeviceFormFields"
import { type DeviceFormValues, deviceFormSchema } from "./deviceForm"

interface DeviceEditDialogProps {
  device: DevicePublic
  onSuccess: () => void
}

function toFormValues(device: DevicePublic): DeviceFormValues {
  return {
    device_code: device.device_code,
    name: device.name,
    model: device.model ?? "",
    manufacturer: device.manufacturer ?? "",
    location: device.location ?? "",
    purchase_date: device.purchase_date ?? "",
    commissioned_at: device.commissioned_at ?? "",
    notes: device.notes ?? "",
    category_ids: device.categories?.map((category) => category.id) ?? [],
  }
}

function toUpdatePayload(
  values: DeviceFormValues,
  expectedVersion: number,
): DeviceUpdate {
  return {
    device_code: values.device_code.trim(),
    name: values.name.trim(),
    model: values.model?.trim() || null,
    manufacturer: values.manufacturer?.trim() || null,
    location: values.location?.trim() || null,
    purchase_date: values.purchase_date || null,
    commissioned_at: values.commissioned_at || null,
    notes: values.notes?.trim() || null,
    category_ids: values.category_ids,
    expected_version: expectedVersion,
  }
}

export function DeviceEditDialog({ device, onSuccess }: DeviceEditDialogProps) {
  const [isOpen, setIsOpen] = useState(false)
  const queryClient = useQueryClient()
  const { showSuccessToast, showErrorToast } = useCustomToast()
  const form = useForm<DeviceFormValues>({
    resolver: zodResolver(deviceFormSchema),
    defaultValues: toFormValues(device),
    mode: "onBlur",
  })

  const mutation = useMutation({
    mutationFn: (values: DeviceFormValues) =>
      DevicesService.updateDevice({
        path: { device_id: device.id },
        body: toUpdatePayload(values, device.version),
      }),
    onSuccess: () => {
      showSuccessToast("Device updated successfully")
      setIsOpen(false)
      onSuccess()
    },
    onError: handleError.bind(showErrorToast),
    onSettled: async () => {
      await queryClient.invalidateQueries({ queryKey: ["devices"] })
    },
  })

  return (
    <Dialog
      open={isOpen}
      onOpenChange={(open) => {
        setIsOpen(open)
        if (open) {
          form.reset(toFormValues(device))
        }
      }}
    >
      <DropdownMenuItem
        onSelect={(event) => event.preventDefault()}
        onClick={() => setIsOpen(true)}
      >
        <Pencil />
        Edit Device
      </DropdownMenuItem>
      <DialogContent className="max-h-[90vh] overflow-y-auto sm:max-w-2xl">
        <Form {...form}>
          <form
            onSubmit={form.handleSubmit((values) => mutation.mutate(values))}
          >
            <DialogHeader>
              <DialogTitle>Edit Device</DialogTitle>
              <DialogDescription>
                Update device information. Lifecycle status is managed
                separately.
              </DialogDescription>
            </DialogHeader>
            <DeviceFormFields form={form} />
            <DialogFooter>
              <DialogClose asChild>
                <Button type="button" variant="outline">
                  Cancel
                </Button>
              </DialogClose>
              <LoadingButton type="submit" loading={mutation.isPending}>
                Save Changes
              </LoadingButton>
            </DialogFooter>
          </form>
        </Form>
      </DialogContent>
    </Dialog>
  )
}
