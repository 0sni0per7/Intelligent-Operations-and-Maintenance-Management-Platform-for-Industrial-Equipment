import { zodResolver } from "@hookform/resolvers/zod"
import { useMutation, useQueryClient } from "@tanstack/react-query"
import { Plus } from "lucide-react"
import { useState } from "react"
import { useForm } from "react-hook-form"

import { type DeviceCreate, DevicesService } from "@/client"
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
import { Form } from "@/components/ui/form"
import { LoadingButton } from "@/components/ui/loading-button"
import useCustomToast from "@/hooks/useCustomToast"
import { handleError } from "@/utils"
import { DeviceFormFields } from "./DeviceFormFields"
import {
  type DeviceFormValues,
  deviceFormSchema,
  emptyDeviceFormValues,
} from "./deviceForm"

function toCreatePayload(values: DeviceFormValues): DeviceCreate {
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
  }
}

export function DeviceCreateDialog() {
  const [isOpen, setIsOpen] = useState(false)
  const queryClient = useQueryClient()
  const { showSuccessToast, showErrorToast } = useCustomToast()
  const form = useForm<DeviceFormValues>({
    resolver: zodResolver(deviceFormSchema),
    defaultValues: emptyDeviceFormValues(),
    mode: "onBlur",
  })

  const mutation = useMutation({
    mutationFn: (values: DeviceFormValues) =>
      DevicesService.createDevice({ body: toCreatePayload(values) }),
    onSuccess: () => {
      showSuccessToast("Device created successfully")
      form.reset(emptyDeviceFormValues())
      setIsOpen(false)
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
        if (!open) {
          form.reset(emptyDeviceFormValues())
        }
      }}
    >
      <DialogTrigger asChild>
        <Button>
          <Plus />
          Add Device
        </Button>
      </DialogTrigger>
      <DialogContent className="max-h-[90vh] overflow-y-auto sm:max-w-2xl">
        <Form {...form}>
          <form
            onSubmit={form.handleSubmit((values) => mutation.mutate(values))}
          >
            <DialogHeader>
              <DialogTitle>Add Device</DialogTitle>
              <DialogDescription>
                New devices start with an idle status. Use the status action to
                commission or change lifecycle state.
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
                Create Device
              </LoadingButton>
            </DialogFooter>
          </form>
        </Form>
      </DialogContent>
    </Dialog>
  )
}
