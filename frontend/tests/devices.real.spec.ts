import { expect, test } from "@playwright/test"

const apiUrl = process.env.VITE_API_URL ?? "http://127.0.0.1:18000"
const expectedDevices = Number(process.env.DAY8_EXPECTED_DEVICES ?? "31")
const expectedInService = Number(process.env.DAY8_EXPECTED_IN_SERVICE ?? "6")
const expectedCategory105 = Number(
  process.env.DAY8_EXPECTED_CATEGORY_105 ?? "6",
)

test.skip(
  process.env.DAY8_REAL_E2E !== "1",
  "Requires an explicitly seeded isolated backend",
)

test("Devices page uses real server pagination and loads all categories", async ({
  page,
}) => {
  await page.goto("/devices")

  await expect(page.getByRole("heading", { name: "Devices" })).toBeVisible()
  await expect(
    page.getByText(`Showing 1 to 10 of ${expectedDevices} entries`, {
      exact: true,
    }),
  ).toBeVisible()
  await expect(page.getByText("EQ-030", { exact: true })).toBeVisible()

  const nextPageRequest = page.waitForRequest((request) => {
    const url = new URL(request.url())
    return (
      request.method() === "GET" &&
      url.pathname.endsWith("/api/v1/devices/") &&
      url.searchParams.get("skip") === "10" &&
      url.searchParams.get("limit") === "10"
    )
  })
  await page.getByRole("button", { name: "Go to next page" }).click()
  await nextPageRequest
  await expect(
    page.getByText(`Showing 11 to 20 of ${expectedDevices} entries`, {
      exact: true,
    }),
  ).toBeVisible()

  const pageSizeRequest = page.waitForRequest((request) => {
    const url = new URL(request.url())
    return (
      request.method() === "GET" &&
      url.pathname.endsWith("/api/v1/devices/") &&
      url.searchParams.get("skip") === "0" &&
      url.searchParams.get("limit") === "25"
    )
  })
  await page.getByRole("combobox").nth(2).click()
  await page.getByRole("option", { name: "25", exact: true }).click()
  await pageSizeRequest
  await expect(
    page.getByText(`Showing 1 to 25 of ${expectedDevices} entries`, {
      exact: true,
    }),
  ).toBeVisible()

  await page.getByRole("combobox").nth(1).click()
  await expect(
    page.getByRole("option", { name: "Day8 Category 105", exact: true }),
  ).toBeVisible()
})

test("Devices filters use real status, category and exact-code queries", async ({
  page,
}) => {
  await page.goto("/devices")

  const statusRequest = page.waitForRequest((request) => {
    const url = new URL(request.url())
    return (
      request.method() === "GET" &&
      url.pathname.endsWith("/api/v1/devices/") &&
      url.searchParams.get("status") === "in_service"
    )
  })
  await page.getByRole("combobox").nth(0).click()
  await page.getByRole("option", { name: "In service", exact: true }).click()
  await statusRequest
  await expect(
    page.getByText(
      `Showing 1 to ${expectedInService} of ${expectedInService} entries`,
      {
        exact: true,
      },
    ),
  ).toBeVisible()

  await page.goto("/devices")
  const categoryRequest = page.waitForRequest((request) => {
    const url = new URL(request.url())
    return (
      request.method() === "GET" &&
      url.pathname.endsWith("/api/v1/devices/") &&
      url.searchParams.has("category_id")
    )
  })
  await page.getByRole("combobox").nth(1).click()
  await page
    .getByRole("option", { name: "Day8 Category 105", exact: true })
    .click()
  await categoryRequest
  await expect(
    page.getByText(
      `Showing 1 to ${expectedCategory105} of ${expectedCategory105} entries`,
      { exact: true },
    ),
  ).toBeVisible()

  await page.goto("/devices")
  const deviceCodeInput = page.getByLabel("Device code")
  const exactRequest = page.waitForRequest((request) => {
    const url = new URL(request.url())
    return (
      request.method() === "GET" &&
      url.pathname.endsWith("/api/v1/devices/") &&
      url.searchParams.get("device_code") === "EQ-00"
    )
  })
  await deviceCodeInput.fill("EQ-00")
  await exactRequest
  await expect(
    page.getByText("Showing 1 to 1 of 1 entries", { exact: true }),
  ).toBeVisible()
  await expect(page.getByText("EQ-00", { exact: true })).toBeVisible()

  const noMatchRequest = page.waitForRequest((request) => {
    const url = new URL(request.url())
    return (
      request.method() === "GET" &&
      url.pathname.endsWith("/api/v1/devices/") &&
      url.searchParams.get("device_code") === "EQ-0"
    )
  })
  await deviceCodeInput.fill("EQ-0")
  await noMatchRequest
  await expect(
    page.getByText("No matching devices", { exact: true }),
  ).toBeVisible()
})

test("Regular authenticated user can view Devices without action controls", async ({
  browser,
  request,
}) => {
  const email = `day8-normal-${Date.now()}@example.com`
  const password = "Day8Normal!2026"
  const signupResponse = await request.post(`${apiUrl}/api/v1/users/signup`, {
    data: {
      email,
      password,
      full_name: "Day 8 Normal User",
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

    await page.goto("/devices")
    await expect(page.getByRole("heading", { name: "Devices" })).toBeVisible()
    await expect(
      page.getByRole("button", { name: "Device actions unavailable" }),
    ).toHaveCount(0)
  } finally {
    await context.close()
  }
})

test("Devices page renders on a mobile viewport", async ({
  page,
}, testInfo) => {
  await page.setViewportSize({ width: 390, height: 844 })
  await page.goto("/devices")

  await expect(page.getByRole("heading", { name: "Devices" })).toBeVisible()
  await expect(page.getByRole("table")).toBeVisible()
  await expect(
    page.getByText(`Showing 1 to 10 of ${expectedDevices} entries`, {
      exact: true,
    }),
  ).toBeVisible()

  const pageHasHorizontalOverflow = await page.evaluate(
    () =>
      document.documentElement.scrollWidth >
      document.documentElement.clientWidth,
  )
  expect(pageHasHorizontalOverflow).toBe(false)

  await page.screenshot({
    path: testInfo.outputPath("day8-devices-real-mobile.png"),
    fullPage: true,
  })
})
