import { expect, test } from "@playwright/test"

const apiUrl = process.env.VITE_API_URL ?? "http://127.0.0.1:18000"

test.skip(
  process.env.DEVICE_HISTORY_REAL_E2E !== "1",
  "Requires an explicitly migrated real backend",
)

test.describe.configure({ mode: "serial" })

function uniqueCode(prefix: string): string {
  return `${prefix}-${Date.now()}-${Math.floor(Math.random() * 10_000)}`
}

async function getSuperuserToken(page: import("@playwright/test").Page) {
  await page.goto("/")
  const token = await page.evaluate(() => localStorage.getItem("access_token"))
  expect(token).toBeTruthy()
  return token as string
}

test("superuser history drawer loads cursor pages and immutable differences", async ({
  page,
  request,
}) => {
  const token = await getSuperuserToken(page)
  const headers = { Authorization: `Bearer ${token}` }
  const code = uniqueCode("history-cursor")
  const created = await request.post(`${apiUrl}/api/v1/devices/`, {
    headers,
    data: { device_code: code, name: "History Cursor Device" },
  })
  expect(created.ok()).toBe(true)
  const device = (await created.json()) as { id: string; version: number }

  let currentVersion = device.version
  for (let index = 1; index <= 26; index += 1) {
    const updated = await request.put(`${apiUrl}/api/v1/devices/${device.id}`, {
      headers,
      data: {
        name: `History Cursor Device ${index}`,
        expected_version: currentVersion,
      },
    })
    expect(updated.ok()).toBe(true)
    currentVersion = ((await updated.json()) as { version: number }).version
  }

  await page.goto("/devices")
  const row = page.getByRole("row").filter({
    has: page.getByText(code, { exact: true }),
  })
  await row.getByRole("button", { name: "Device actions" }).click()
  await page.getByRole("menuitem", { name: "View History" }).click()

  const sheet = page.getByRole("dialog")
  await expect(
    sheet.getByRole("heading", { name: "Device history" }),
  ).toBeVisible()
  await expect(sheet.getByRole("button", { name: "Load more" })).toBeVisible()
  await sheet.getByRole("button", { name: "Load more" }).click()
  await expect(sheet.getByRole("button", { name: "Load more" })).toHaveCount(0)

  const createdEntry = sheet.getByRole("button", {
    name: /Device created/,
  })
  await createdEntry.scrollIntoViewIfNeeded()
  await createdEntry.click()
  await expect(sheet.getByText("Field changes")).toBeVisible()
  await expect(
    sheet.getByText("Snapshot schema", { exact: false }),
  ).toBeVisible()
  await expect(
    sheet.getByText(/Rollback|Edit Device|Delete Device/i),
  ).toHaveCount(0)
})

test("superuser can open history from the recycle bin", async ({
  page,
  request,
}) => {
  const token = await getSuperuserToken(page)
  const headers = { Authorization: `Bearer ${token}` }
  const code = uniqueCode("history-recycled")
  const created = await request.post(`${apiUrl}/api/v1/devices/`, {
    headers,
    data: { device_code: code, name: "Recycled History Device" },
  })
  expect(created.ok()).toBe(true)
  const device = (await created.json()) as { id: string; version: number }
  const deleted = await request.fetch(`${apiUrl}/api/v1/devices/${device.id}`, {
    method: "DELETE",
    headers,
    data: {
      reason_code: "data_error",
      expected_version: device.version,
      idempotency_key: `history-recycle-${device.id}`,
    },
  })
  expect(deleted.ok()).toBe(true)

  await page.goto("/device-recycle-bin")
  const row = page.getByRole("row").filter({
    has: page.getByText(code, { exact: true }),
  })
  await row.getByRole("button", { name: "Recycle bin actions" }).click()
  await page.getByRole("menuitem", { name: "View History" }).click()
  const sheet = page.getByRole("dialog")
  await expect(
    sheet.getByText("Moved to recycle bin", { exact: false }),
  ).toBeVisible()
  await expect(
    sheet.getByText("Device created", { exact: false }),
  ).toBeVisible()
})

test("normal user sees read-only history but no management actions", async ({
  browser,
  page,
  request,
}) => {
  const token = await getSuperuserToken(page)
  const headers = { Authorization: `Bearer ${token}` }
  const code = uniqueCode("history-normal")
  const created = await request.post(`${apiUrl}/api/v1/devices/`, {
    headers,
    data: { device_code: code, name: "Normal User History Device" },
  })
  expect(created.ok()).toBe(true)

  const email = `device-history-normal-${Date.now()}@example.com`
  const password = "DeviceHistory!2026"
  const signup = await request.post(`${apiUrl}/api/v1/users/signup`, {
    data: { email, password, full_name: "History Normal User" },
  })
  expect(signup.ok()).toBe(true)

  const context = await browser.newContext({
    baseURL: process.env.PLAYWRIGHT_BASE_URL ?? "http://localhost:5173",
    storageState: { cookies: [], origins: [] },
  })
  const normalPage = await context.newPage()
  try {
    await normalPage.goto("/login")
    await normalPage.getByTestId("email-input").fill(email)
    await normalPage.getByTestId("password-input").fill(password)
    await normalPage.getByRole("button", { name: "Log In" }).click()
    await normalPage.waitForURL("/")
    await normalPage.goto("/devices")
    const row = normalPage.getByRole("row").filter({
      has: normalPage.getByText(code, { exact: true }),
    })
    await row.getByRole("button", { name: "Device actions" }).click()
    await expect(
      normalPage.getByRole("menuitem", { name: "View History" }),
    ).toBeVisible()
    await expect(
      normalPage.getByRole("menuitem", { name: "Edit Device" }),
    ).toHaveCount(0)
    await normalPage.getByRole("menuitem", { name: "View History" }).click()
    await expect(
      normalPage.getByRole("dialog").getByRole("heading", {
        name: "Device history",
      }),
    ).toBeVisible()
  } finally {
    await context.close()
  }
})
