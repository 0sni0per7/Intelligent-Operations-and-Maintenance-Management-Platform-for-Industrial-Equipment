import { z } from "zod"

export const deviceFormSchema = z.object({
  device_code: z.string().trim().min(1, "Device code is required").max(64),
  name: z.string().trim().min(1, "Name is required").max(255),
  model: z.string().max(128).optional(),
  manufacturer: z.string().max(255).optional(),
  location: z.string().max(255).optional(),
  purchase_date: z.string().optional(),
  commissioned_at: z.string().optional(),
  notes: z.string().max(2000).optional(),
  category_ids: z.array(z.string()),
})

export type DeviceFormValues = z.infer<typeof deviceFormSchema>

export function emptyDeviceFormValues(): DeviceFormValues {
  return {
    device_code: "",
    name: "",
    model: "",
    manufacturer: "",
    location: "",
    purchase_date: "",
    commissioned_at: "",
    notes: "",
    category_ids: [],
  }
}
