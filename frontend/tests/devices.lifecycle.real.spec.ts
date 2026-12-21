import { expect, test } from "@playwright/test"

const apiUrl = process.env.VITE_API_URL ?? "http://127.0.0.1:18000"

test.skip(
  process.env.DEVICE_LIFECYCLE_REAL_E2E !== "1",
  "Requires an explicitly seeded isolated backend",
)

test.describe.configure({ mode: "serial" })

function uniqueCode(prefix: string): string {
  return `${prefix}-${Date.now()}-${Math.floor(Math.random() * 10_000)}`
}

async function getSuperuserToken(page: import("@playwright/test").Page) {
  const token = await page.evaluate(() => localStorage.getItem("access_token"))
  expect(token).toBeTruthy()
  return token as string
}

test("device lifecycle survives create, delete, recycle, restore and status changes", async ({
  page,
}) => {
  const lowerCode = uniqueCode("life-cycle")
  const upperCode = lowerCode.toUpperCase()

  await page.goto("/devices")
  await page.getByRole("button", { name: "Add Device" }).click()
  let dialog = page.getByRole("dialog")
  await dialog.getByLabel(/Device code/).fill(lowerCode)
  await dialog.getByLabel(/Name/).fill("Lifecycle Lower")
  await dialog.getByRole("button", { name: "Create Device" }).click()
  await expect(page.getByText(lowerCode, { exact: true })).toBeVisible()

  await page.getByRole("button", { name: "Add Device" }).click()
  dialog = page.getByRole("dialog")
  await dialog.getByLabel(/Device code/).fill(upperCode)
  await dialog.getByLabel(/Name/).fill("Lifecycle Upper")
  await dialog.getByRole("button", { name: "Create Device" }).click()
  await expect(page.getByText(upperCode, { exact: true })).toBeVisible()

  const lowerRow = page.getByRole("row").filter({
    has: page.getByText(lowerCode, { exact: true }),
  })
  await lowerRow.getByRole("button", { name: "Device actions" }).click()
  await page.getByRole("menuitem", { name: "Move to Recycle Bin" }).click()
  dialog = page.getByRole("dialog")
  await dialog.getByRole("combobox").click()
  await page
    .getByRole("option", { name: "Device information error", exact: true })
    .click()
  await dialog.getByRole("button", { name: "Move to Recycle Bin" }).click()
  await expect(page.getByText(lowerCode, { exact: true })).toHaveCount(0)

  await page.goto("/device-recycle-bin")
  await expect(
    page.getByRole("heading", { name: "Device Recycle Bin" }),
  ).toBeVisible()
  const recycledRow = page.getByRole("row").filter({
    has: page.getByText(lowerCode, { exact: true }),
  })
  await expect(recycledRow).toBeVisible()
  await recycledRow.getByRole("button", { name: "Recycle bin actions" }).click()
  await page.getByRole("menuitem", { name: "Restore Device" }).click()
  await expect(page.getByText(lowerCode, { exact: true })).toHaveCount(0)

  await page.goto("/devices")
  const restoredRow = page.getByRole("row").filter({
    has: page.getByText(lowerCode, { exact: true }),
  })
  await expect(restoredRow).toBeVisible()
  await restoredRow.getByRole("button", { name: "Device actions" }).click()
  await page.getByRole("menuitem", { name: "Change Status" }).click()
  dialog = page.getByRole("dialog")
  await dialog.getByRole("combobox").click()
  await page.getByRole("option", { name: "In service", exact: true }).click()
  await dialog
    .getByLabel(/Reason/)
    .fill("Real environment lifecycle acceptance")
  await dialog.getByRole("button", { name: "Update Status" }).click()
  await expect(
    restoredRow.getByText("In service", { exact: true }),
  ).toBeVisible()

  await restoredRow.getByRole("button", { name: "Device actions" }).click()
  await page.getByRole("menuitem", { name: "Change Status" }).click()
  dialog = page.getByRole("dialog")
  await dialog.getByRole("combobox").click()
  await page.getByRole("option", { name: "Idle", exact: true }).click()
  await dialog.getByRole("button", { name: "Update Status" }).click()
  await expect(restoredRow.getByText("Idle", { exact: true })).toBeVisible()

  await restoredRow.getByRole("button", { name: "Device actions" }).click()
  await page.getByRole("menuitem", { name: "Change Status" }).click()
  dialog = page.getByRole("dialog")
  await dialog.getByRole("combobox").click()
  await expect(
    page.getByRole("option", { name: "Scrapped", exact: true }),
  ).toHaveCount(0)
})

test("batch deletion keeps a stale item and deletes the current item", async ({
  page,
  request,
}) => {
  await page.goto("/")
  const token = await getSuperuserToken(page)
  const headers = { Authorization: `Bearer ${token}` }
  const currentCode = uniqueCode("batch-current")
  const staleCode = uniqueCode("batch-stale")

  for (const [code, name] of [
    [currentCode, "Batch Current"],
    [staleCode, "Batch Stale"],
  ]) {
    const response = await request.post(`${apiUrl}/api/v1/devices/`, {
      headers,
      data: { device_code: code, name },
    })
    expect(response.ok()).toBe(true)
  }

  await page.goto("/devices")
  await expect(page.getByText(currentCode, { exact: true })).toBeVisible()
  await expect(page.getByText(staleCode, { exact: true })).toBeVisible()

  const staleListResponse = await request.get(
    `${apiUrl}/api/v1/devices/?device_code=${encodeURIComponent(staleCode)}`,
    { headers },
  )
  const staleDevice = (await staleListResponse.json()).data[0]
  const transitionResponse = await request.post(
    `${apiUrl}/api/v1/devices/${staleDevice.id}/status-transitions`,
    {
      headers,
      data: {
        target_status: "maintenance",
        reason: "Create a stale UI version",
        expected_version: staleDevice.version,
        idempotency_key: `stale-${Date.now()}`,
      },
    },
  )
  expect(transitionResponse.ok()).toBe(true)

  await page
    .getByRole("checkbox", { name: `Select device ${currentCode}` })
    .check()
  await page
    .getByRole("checkbox", { name: `Select device ${staleCode}` })
    .check()
  await page.getByRole("button", { name: /Move Selected/ }).click()
  const dialog = page.getByRole("dialog")
  await dialog
    .getByRole("button", { name: "Move Selected", exact: true })
    .click()

  await expect(page.getByText(staleCode, { exact: true })).toBeVisible()
  await expect(page.getByText("Device version conflict")).toBeVisible()
})

test("batch restore requires confirmation", async ({ page, request }) => {
  await page.goto("/")
  const token = await getSuperuserToken(page)
  const headers = { Authorization: `Bearer ${token}` }
  const firstCode = uniqueCode("batch-restore-one")
  const secondCode = uniqueCode("batch-restore-two")

  for (const [code, name] of [
    [firstCode, "Batch Restore One"],
    [secondCode, "Batch Restore Two"],
  ]) {
    const created = await request.post(`${apiUrl}/api/v1/devices/`, {
      headers,
      data: { device_code: code, name },
    })
    expect(created.ok()).toBe(true)
    const device = await created.json()
    const deleted = await request.fetch(
      `${apiUrl}/api/v1/devices/${device.id}`,
      {
        method: "DELETE",
        headers,
        data: {
          reason_code: "deactivated",
          expected_version: device.version,
          idempotency_key: `batch-restore-confirm-${device.id}`,
        },
      },
    )
    expect(deleted.ok()).toBe(true)
  }

  await page.goto("/device-recycle-bin")
  await page.getByRole("checkbox", { name: `Select ${firstCode}` }).check()
  await page.getByRole("checkbox", { name: `Select ${secondCode}` }).check()
  await page.getByRole("button", { name: "Restore Selected" }).click()
  await expect(
    page.getByRole("heading", { name: "Restore Selected Devices?" }),
  ).toBeVisible()
  await page.getByRole("button", { name: "Confirm Restore" }).click()
  await expect(page.getByText(`2 devices restored`)).toBeVisible()

  await page.goto("/devices")
  await expect(page.getByText(firstCode, { exact: true })).toBeVisible()
  await expect(page.getByText(secondCode, { exact: true })).toBeVisible()
})

test("normal user cannot access the device recycle bin", async ({
  browser,
  request,
}) => {
  const email = `device-lifecycle-normal-${Date.now()}@example.com`
  const password = "DeviceLifecycle!2026"
  const signupResponse = await request.post(`${apiUrl}/api/v1/users/signup`, {
    data: {
      email,
      password,
      full_name: "Lifecycle Normal User",
    },
  })
  expect(signupResponse.ok()).toBe(true)

  const context = await browser.newContext({
    baseURL: process.env.PLAYWRIGHT_BASE_URL ?? "http://localhost:5173",
    storageState: { cookies: [], origins: [] },
  })
  const page = await context.newPage()
  try {
    await page.goto("/login")
    await page.getByTestId("email-input").fill(email)
    await page.getByTestId("password-input").fill(password)
    await page.getByRole("button", { name: "Log In" }).click()
    await page.waitForURL("/")
    await page.goto("/device-recycle-bin")
    await expect(
      page.getByRole("heading", { name: "Superuser access required" }),
    ).toBeVisible()
  } finally {
    await context.close()
  }
})
