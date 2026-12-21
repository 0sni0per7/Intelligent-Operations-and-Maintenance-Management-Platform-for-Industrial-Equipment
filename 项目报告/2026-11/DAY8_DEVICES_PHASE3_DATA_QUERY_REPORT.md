# Day 8 Phase 3：Devices 页面数据查询与筛选联动报告

> 实施日期：2026-11-19
>
> 范围：Devices 页面真实查询接入、服务端分页、筛选联动和页面状态。
>
> 结果：实现完成；TypeScript、Biome、现有 Bun 测试、行为探针和模拟 API 浏览器验证通过。真实后端验证因本地服务与数据库未运行而未执行。

## 1. 阶段目标与实际完成范围

本阶段完成：

- 使用现有 `DevicesService` 查询设备列表。
- 使用现有 `DeviceCategoriesService` 获取全部分类。
- 接入 `DataTable` 的服务端分页参数和真实总数。
- 状态、分类、设备编号筛选与查询参数联动。
- 设备编号 300ms debounce。
- 首次加载、后台刷新、错误、空数据和筛选无结果状态。
- 普通用户与 superuser 的操作列差异。

本阶段未实现：

- 设备创建、编辑、删除。
- 后端、数据库、迁移、OpenAPI 或生成 Client 修改。
- 设备编号模糊搜索。
- Items、Admin、Sidebar 或其他无关模块重构。

## 2. 修改文件清单

### 2.1 修改

- `frontend/src/routes/_layout/devices.tsx`
  - Devices 页面查询、reducer、debounce、分页、分类读取和页面状态。
- `frontend/src/components/Devices/DeviceFilters.tsx`
  - 最小缺陷修复：将分类状态 `SelectLabel` 包裹到 Radix `SelectGroup` 中。
  - 未改变 props、筛选行为或视觉样式。

### 2.2 新增

- `项目报告/2026-11/DAY8_DEVICES_PHASE3_DATA_QUERY_REPORT.md`
  - 本报告。

没有新增 Devices query hook 或辅助源文件。当前查询逻辑集中在 route 内，仍可导出 reducer、参数构造和分类读取函数用于行为验证。

## 3. 设备 API 实际调用方式

实际生成的 Client 签名：

```text
DevicesService.readDevices({
  query: {
    skip,
    limit,
    status?,
    category_id?,
    device_code?
  }
})
```

实际响应类型：

```text
{
  data: DevicePublic[],
  count: number
}
```

实现中使用：

```text
skip = pageIndex * pageSize
limit = pageSize
```

仅当筛选值为有效业务值时传入：

- 状态不是 `"all"` 时传 `status`。
- 分类不是 `"all"` 时传 `category_id`。
- 设备编号非空时传 trim 后的 `device_code`。

设备编号保持后端精确匹配，没有把输入转换为包含式查询。

### 3.1 实际字段差异

任务参考设计使用 `total` 描述总数，实际生成类型和后端响应字段均为 `count`。实现直接使用真实 `count`，未修改 OpenAPI 或 Client。

## 4. 分类全量读取

实际 Client 方法：

```text
DeviceCategoriesService.categoriesReadDeviceCategories({
  query: { skip, limit: 100 }
})
```

实际响应：

```text
{
  data: DeviceCategoryPublic[],
  count: number
}
```

实现流程：

1. 从 `skip = 0`、`limit = 100` 开始请求。
2. 累加当前页分类。
3. 使用 `skip + 当前页长度` 计算下一页位置。
4. 当累计数量达到响应 `count`，或空页时停止。

行为探针模拟 `count = 150`，确认实际发起：

```text
{ skip: 0, limit: 100 }
{ skip: 100, limit: 100 }
```

最终返回 150 个分类。

## 5. TanStack Query 设计

设备列表 query key：

```text
["devices", "list", queryParams]
```

其中 `queryParams` 包含当前完整分页和有效筛选条件，分页或筛选变化会产生独立缓存键。

分类 query key：

```text
["device-categories", "all"]
```

设备列表使用：

```text
placeholderData: keepPreviousData
```

后台重新请求期间保留上一页数据，同时通过 `isFetching` 禁用 DataTable 翻页和每页数量控件，避免页面闪烁。

分类查询与设备列表查询相互独立。分类错误不会阻止设备列表请求。

## 6. 筛选、debounce 与分页联动

页面使用单个 reducer 集中管理：

- `pageIndex`
- `pageSize`
- 状态筛选
- 分类筛选
- 原始设备编号输入
- 已应用设备编号

联动规则：

- 状态变化后 `pageIndex = 0`。
- 分类变化后 `pageIndex = 0`。
- 设备编号在 300ms debounce 后提交，并重置到第一页。
- 设备编号输入阶段只更新受控输入，不产生查询参数。
- 每页数量变化后重置到第一页。
- 清空筛选时保留当前 `pageSize`，其余条件回到初始状态。
- 如果后端总数变化导致当前页超出最后页，自动回到有效末页。

DataTable 接收：

- 当前 `pageIndex`
- 当前 `pageSize`
- 后端返回的 `count`
- 分页变化回调
- `isFetching`

没有使用当前页数据长度代替总数，也没有在前端过滤当前页冒充服务端筛选。

## 7. 加载、错误和空状态

- 首次加载：渲染现有 `PendingDevices`。
- 后台重新请求：保留上一页数据，DataTable 保持 visible 并使用 `isFetching` 状态。
- 首次查询错误：显示 destructive `Alert` 和 Retry 按钮。
- 有旧数据时刷新错误：保留表格，同时在上方显示错误提示。
- 无任何设备和筛选：显示 `No devices yet`。
- 存在筛选条件但无结果：显示 `No matching devices` 和 `Clear filters`。

401/403 继续由 `main.tsx` 中现有 QueryCache 全局处理，Devices 页面没有重复实现认证跳转逻辑。

## 8. 权限控制

- 页面直接使用现有 `useAuth`。
- 普通用户始终调用相同设备与分类读取接口。
- 列定义仍通过 Phase 2 的严格判断 `currentUser?.is_superuser === true` 决定是否追加操作列。
- superuser 只看到禁用占位操作按钮。
- 本阶段没有写操作。

模拟 API 浏览器验证确认：

- superuser 首屏有 10 个禁用操作占位按钮。
- 普通用户操作占位按钮数量为 0。

## 9. 实际执行验证

### 9.1 实施前 RED 探针

验证 reducer 和查询参数构造接口：

```text
bun -e ...
```

结果：

```text
AssertionError: Expected values to be strictly equal:
+ actual   - expected
+ "undefined"
- "function"
exit code 1
```

失败原因符合预期：目标 reducer 和参数构造函数尚未实现。

### 9.2 TypeScript

```text
bunx tsc -p tsconfig.build.json
```

结果：

```text
exit code 0
无诊断输出
```

### 9.3 Biome

```text
bunx biome check --no-errors-on-unmatched --files-ignore-unknown=true src/routes/_layout/devices.tsx src/components/Devices/DeviceFilters.tsx
```

结果：

```text
Checked 2 files in 13ms. No fixes applied.
exit code 0
```

### 9.4 Bun tests

```text
bun test tests-bun
```

结果：

```text
3 pass
0 fail
3 expect() calls
Ran 3 tests across 2 files.
exit code 0
```

### 9.5 最终行为探针

临时 `bun -e` 探针覆盖：

- `"all"` 不进入 API 参数。
- 状态和分类变化重置页码。
- 设备编号 trim、提交后重置页码。
- 查询 key 包含分页参数。
- 实际 queryFn 使用生成 Service。
- 分类 `count = 150` 时完整拉取两页。

结果：

```text
phase-3 final behavior probe passed
exit code 0
```

### 9.6 真实 Chrome 页面验证

本机真实后端、PostgreSQL 和 Docker API 未运行：

```text
5173 False
8000 False
5432 False
5433 False
docker compose ps: permission denied
```

因此无法连接真实后端。为避免把模拟结果冒充真实接口验证，本次使用：

- 真实 Vite + React + TanStack Query + Radix + 系统 Chrome。
- Playwright 请求拦截模拟 `/api/v1/users/me`、设备列表和分类响应。

浏览器覆盖并通过：

- Devices 首次加载。
- 设备列表显示。
- 服务端分页和 `Showing x to y of count entries`。
- 下一页请求 `skip = 10`。
- 每页数量从 10 改为 25，请求 `skip = 0, limit = 25`。
- 页码在第 2 页时修改状态，请求重置为 `skip = 0`。
- 状态筛选。
- 分类筛选。
- 状态与分类组合。
- 设备编号 100ms 内不请求，300ms 后请求。
- 设备编号 `EQ-00` 不会匹配 `EQ-001` 到 `EQ-023`，验证精确匹配。
- 筛选无结果空态。
- Clear filters 清空所有查询条件。
- 分类加载失败时，状态和设备编号筛选仍可使用。
- 设备列表错误提示与 Retry 恢复。
- 普通用户不显示操作列。
- superuser 显示禁用操作占位。

结果：

```text
{"result":"mock browser validation passed","deviceRequests":10,...}
exit code 0
```

桌面截图：

```text
C:\Users\lenovo\.codex\visualizations\2026\11\19\01a1f2e9-70df-76f2-9b00-afce11693274\day8-devices-phase3-desktop.png
```

移动端截图：

```text
C:\Users\lenovo\.codex\visualizations\2026\11\19\01a1f2e9-70df-76f2-9b00-afce11693274\day8-devices-phase3-mobile.png
```

截图人工检查未发现文字重叠。移动端表格沿用现有 DataTable 的横向内容布局。

## 10. 未执行测试及原因

- 未执行真实后端 API、数据库或端到端页面验证：本地相关端口未监听，Docker API 不可访问。
- 未运行仓库现有 Playwright 全量套件：其认证与数据依赖真实后端，本阶段环境不满足。
- 未运行生产 Build：任务要求的是 TypeScript 和 Biome 检查；开发服务器已在沙箱外成功用于浏览器验证。

## 11. 问题和解决方案

### 11.1 分页字段命名

实际字段是 `count`，不是设计描述中的 `total`。实现按真实生成类型使用 `count`。

### 11.2 Radix SelectLabel 阻断

首次真实 Chrome 渲染发现 Phase 2 `DeviceFilters` 在分类加载状态直接渲染 `SelectLabel`，触发：

```text
Error: SelectLabel must be used within SelectGroup
```

解决方式：

- 仅在 `DeviceFilters.tsx` 中新增 `SelectGroup` 导入。
- 将“所有分类”和分类状态/选项包裹到 `SelectGroup`。
- 不改变组件 API、props 和样式。

修复后真实 Chrome 页面正常渲染，分类失败状态也可打开查看。

## 12. 修改边界

严格遵守以下边界：

- 未修改 `DataTable.tsx`。
- 未修改 Items、Admin、Sidebar 或其他路由。
- 未修改 Phase 2 其他三个基础组件。
- 未修改后端、数据库、迁移、OpenAPI 或生成的 API Client。
- 未新增依赖。
- 未执行任何 Git 写操作。
- 未覆盖或恢复其他既有工作区改动。

必要的 Phase 2 修复仅为 `DeviceFilters.tsx` 的 `SelectGroup` 包裹。

## 13. 遗留事项与下一阶段建议

当前无已知页面联动缺陷。人工审查时建议优先确认真实后端数据下的：

- 分类数量超过 100 时的加载性能。
- 设备列表在真实网络延迟下的后台刷新体验。
- 真实 401/403 全局跳转。

下一阶段可单独设计设备创建、编辑和删除，但应在当前只读查询稳定并通过真实后端验收后再开始。
