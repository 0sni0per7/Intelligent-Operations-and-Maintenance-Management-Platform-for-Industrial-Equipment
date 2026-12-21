import { useQuery } from "@tanstack/react-query"
import type { UseFormReturn } from "react-hook-form"

import { Checkbox } from "@/components/ui/checkbox"
import {
  FormControl,
  FormField,
  FormItem,
  FormLabel,
  FormMessage,
} from "@/components/ui/form"
import { Input } from "@/components/ui/input"
import { getDeviceCategoriesQueryOptions } from "./deviceCategoryQueries"
import type { DeviceFormValues } from "./deviceForm"

interface DeviceFormFieldsProps {
  form: UseFormReturn<DeviceFormValues>
}

export function DeviceFormFields({ form }: DeviceFormFieldsProps) {
  const categoriesQuery = useQuery(getDeviceCategoriesQueryOptions())

  return (
    <div className="grid gap-4 py-4">
      <div className="grid gap-4 sm:grid-cols-2">
        <FormField
          control={form.control}
          name="device_code"
          render={({ field }) => (
            <FormItem>
              <FormLabel>Device code *</FormLabel>
              <FormControl>
                <Input
                  {...field}
                  placeholder="Example: EQ-01"
                  autoComplete="off"
                />
              </FormControl>
              <p className="text-xs text-muted-foreground">
                Codes are case-sensitive.
              </p>
              <FormMessage />
            </FormItem>
          )}
        />
        <FormField
          control={form.control}
          name="name"
          render={({ field }) => (
            <FormItem>
              <FormLabel>Name *</FormLabel>
              <FormControl>
                <Input {...field} placeholder="Device name" />
              </FormControl>
              <FormMessage />
            </FormItem>
          )}
        />
      </div>

      <div className="grid gap-4 sm:grid-cols-2">
        <FormField
          control={form.control}
          name="model"
          render={({ field }) => (
            <FormItem>
              <FormLabel>Model</FormLabel>
              <FormControl>
                <Input {...field} value={field.value ?? ""} />
              </FormControl>
              <FormMessage />
            </FormItem>
          )}
        />
        <FormField
          control={form.control}
          name="manufacturer"
          render={({ field }) => (
            <FormItem>
              <FormLabel>Manufacturer</FormLabel>
              <FormControl>
                <Input {...field} value={field.value ?? ""} />
              </FormControl>
              <FormMessage />
            </FormItem>
          )}
        />
      </div>

      <FormField
        control={form.control}
        name="location"
        render={({ field }) => (
          <FormItem>
            <FormLabel>Location</FormLabel>
            <FormControl>
              <Input {...field} value={field.value ?? ""} />
            </FormControl>
            <FormMessage />
          </FormItem>
        )}
      />

      <div className="grid gap-4 sm:grid-cols-2">
        <FormField
          control={form.control}
          name="purchase_date"
          render={({ field }) => (
            <FormItem>
              <FormLabel>Purchase date</FormLabel>
              <FormControl>
                <Input {...field} value={field.value ?? ""} type="date" />
              </FormControl>
              <FormMessage />
            </FormItem>
          )}
        />
        <FormField
          control={form.control}
          name="commissioned_at"
          render={({ field }) => (
            <FormItem>
              <FormLabel>Commissioned date</FormLabel>
              <FormControl>
                <Input {...field} value={field.value ?? ""} type="date" />
              </FormControl>
              <FormMessage />
            </FormItem>
          )}
        />
      </div>

      <FormField
        control={form.control}
        name="category_ids"
        render={({ field }) => (
          <FormItem>
            <FormLabel>Categories</FormLabel>
            <div className="max-h-40 overflow-y-auto rounded-md border p-3">
              {categoriesQuery.isPending ? (
                <p className="text-sm text-muted-foreground">
                  Loading categories...
                </p>
              ) : categoriesQuery.isError ? (
                <p className="text-sm text-destructive">
                  Categories could not be loaded.
                </p>
              ) : categoriesQuery.data.length === 0 ? (
                <p className="text-sm text-muted-foreground">
                  No categories available.
                </p>
              ) : (
                <div className="grid gap-2 sm:grid-cols-2">
                  {categoriesQuery.data.map((category) => {
                    const selected = field.value.includes(category.id)
                    return (
                      <label
                        key={category.id}
                        htmlFor={`device-category-${category.id}`}
                        className="flex items-center gap-2 text-sm"
                      >
                        <Checkbox
                          id={`device-category-${category.id}`}
                          checked={selected}
                          onCheckedChange={(checked) => {
                            field.onChange(
                              checked === true
                                ? [...field.value, category.id]
                                : field.value.filter(
                                    (value) => value !== category.id,
                                  ),
                            )
                          }}
                        />
                        {category.name}
                      </label>
                    )
                  })}
                </div>
              )}
            </div>
            <FormMessage />
          </FormItem>
        )}
      />

      <FormField
        control={form.control}
        name="notes"
        render={({ field }) => (
          <FormItem>
            <FormLabel>Notes</FormLabel>
            <FormControl>
              <textarea
                {...field}
                value={field.value ?? ""}
                rows={3}
                className="border-input placeholder:text-muted-foreground focus-visible:border-ring focus-visible:ring-ring/50 dark:bg-input/30 flex min-h-16 w-full rounded-md border bg-transparent px-3 py-2 text-base shadow-xs outline-none focus-visible:ring-[3px] disabled:cursor-not-allowed disabled:opacity-50 md:text-sm"
              />
            </FormControl>
            <FormMessage />
          </FormItem>
        )}
      />
    </div>
  )
}
