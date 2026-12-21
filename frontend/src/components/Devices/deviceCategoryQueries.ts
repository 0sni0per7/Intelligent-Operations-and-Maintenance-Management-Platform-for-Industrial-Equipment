import { DeviceCategoriesService, type DeviceCategoryPublic } from "@/client"

const PAGE_SIZE = 100

export const DEVICE_CATEGORIES_QUERY_KEY = ["device-categories", "all"] as const

export async function readAllDeviceCategories(): Promise<
  DeviceCategoryPublic[]
> {
  const categories: DeviceCategoryPublic[] = []
  let skip = 0

  while (true) {
    const response =
      await DeviceCategoriesService.categoriesReadDeviceCategories({
        query: { skip, limit: PAGE_SIZE },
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

export function getDeviceCategoriesQueryOptions() {
  return {
    queryKey: DEVICE_CATEGORIES_QUERY_KEY,
    queryFn: readAllDeviceCategories,
  }
}
