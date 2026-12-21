# Day 8 Phase 2：Devices 基础组件实施报告

> 实施日期：2026-11-19
>
> 范围：Devices 基础组件、筛选 UI、权限列和 Pending 骨架。
>
> 结果：四个目标源文件已实现；TypeScript、Biome 和现有 Bun 测试均通过。

## 1. 实施边界

本次仅新增以下四个源文件：

- `frontend/src/components/Devices/deviceOptions.ts`
- `frontend/src/components/Devices/columns.tsx`
- `frontend/src/components/Devices/DeviceFilters.tsx`
- `frontend/src/components/Pending/PendingDevices.tsx`

边界检查结果：

- 未修改 `DataTable.tsx`。
- 未修改 Items、Admin、Sidebar 或 Devices 路由。
- 未修改后端、数据库、迁移、OpenAPI 或生成的 API Client。
- 未接入 TanStack Query，未新增请求或依赖。
- 未执行 Git 写操作。
- 工作区原有未提交改动未被覆盖或清理。

本报告按项目规定单独存放在 `项目报告/2026-11/`，不属于前端源文件改动。

## 2. 文件实现

### 2.1 `deviceOptions.ts`

- 从 API Client 导入 `DeviceStatus`，没有重复定义状态联合类型。
- 提供 `isDeviceStatus(value): value is DeviceStatus` 运行时 guard。
- 使用 `satisfies Record<DeviceStatus, string>` 约束完整状态标签集合。
- 提供六个合法状态的筛选选项。
- 使用 `DEVICE_FILTER_ALL = "all"` 作为统一的全部选项哨兵值。
- 提供 `DeviceStatusFilter = DeviceStatus | "all"` 类型。

当前 API Client 与后端枚举均包含以下六个状态：

```text
in_service
idle
maintenance
out_of_service
retired
scrapped
```

行为探针确认六个状态均被 guard 接受；`undefined`、`null`、空字符串、未知字符串和大小写变体均被拒绝。

### 2.2 `columns.tsx`

- 定义设备编号、设备名称、设备状态、设备分类四列。
- 类型使用 `ColumnDef<DataTableFeatures, DevicePublic>`。
- 状态通过现有 `Badge` 展示，未知运行时值显示 `Unknown`。
- 分类为 `undefined` 或空数组时显示 `Uncategorized`。
- 分类项为单个空名称时显示 `Unnamed category`。
- 操作列仅在 `currentUser?.is_superuser === true` 时追加。
- `undefined`、`false`、缺失字段及非布尔 truthy 值都不会展示操作列。
- 操作列仅渲染一个禁用图标按钮，不包含真实编辑、删除或其他写操作。

### 2.3 `DeviceFilters.tsx`

- 状态、分类和设备编号均为受控 props。
- 不发起 API 请求，不管理服务端查询状态，不实现 debounce。
- 状态筛选严格使用 API 状态选项和 `"all"` 哨兵值。
- 分类筛选使用同一个 `"all"` 哨兵值。
- 分类加载中、加载失败、无分类数据均在分类下拉中提供对应状态文本。
- 分类加载中通过 `aria-busy` 标记分类触发器。
- 加载失败只影响分类选项内容，状态筛选和设备编号输入仍可正常使用。
- 所有 SelectItem 的 value 均非空字符串。

### 2.4 `PendingDevices.tsx`

- 使用项目现有 `Table` 和 `Skeleton` 组件。
- 结构与设备列表四列一致：Device code、Name、Status、Categories。
- 固定渲染五行骨架，不引入新依赖或请求逻辑。

## 3. 实际验证

### 3.1 实现前 RED 探针

命令：

```text
bun -e 'const modules = ["./src/components/Devices/deviceOptions.ts", "./src/components/Devices/columns.tsx", "./src/components/Devices/DeviceFilters.tsx", "./src/components/Pending/PendingDevices.tsx"]; for (const path of modules) { await import(path); } console.log("phase-2 modules available")'
```

结果：

```text
error: Cannot find module './src/components/Devices/deviceOptions.ts'
Bun v1.4.4 (Windows x64)
exit code 1
```

失败原因符合预期：四个目标模块尚未实现。

### 3.2 组件行为探针

在 `frontend/` 下执行临时 `bun -e` 行为探针，未写入仓库测试文件。覆盖：

- 六个合法状态和非法值 guard。
- 严格 superuser 操作列判断。
- 操作列按钮禁用属性与可访问名称。
- 分类 `undefined`、空数组和正常分类数组展示。
- 分类加载中、加载失败、无数据状态下其他筛选控件仍可渲染。
- Select 文件不存在空字符串选项值。
- PendingDevices 四列表头和五行骨架。

结果：

```text
phase-2 behavior probe passed
exit code 0
```

说明：第一次增强探针因用裸 `/disabled/` 误匹配 CSS 类名 `disabled:*` 而失败；改为检查 SSR 的 `disabled=""` 属性后通过。失败属于临时断言过宽，不是组件行为失败。

### 3.3 TypeScript

命令：

```text
bunx tsc -p tsconfig.build.json
```

结果：

```text
exit code 0
无诊断输出
```

### 3.4 Biome

首次检查发现行尾格式、导入顺序和 `hasOwnProperty` 风格问题。

使用合法状态键构造 `Set<string>` 实现 guard，保持 ES2020 目标兼容，然后执行：

```text
bunx biome check --write --unsafe --no-errors-on-unmatched --files-ignore-unknown=true src/components/Devices/deviceOptions.ts src/components/Devices/columns.tsx src/components/Devices/DeviceFilters.tsx src/components/Pending/PendingDevices.tsx
```

结果：

```text
Checked 4 files in 12ms. Fixed 4 files.
exit code 0
```

最终只读检查：

```text
bunx biome check --no-errors-on-unmatched --files-ignore-unknown=true src/components/Devices/deviceOptions.ts src/components/Devices/columns.tsx src/components/Devices/DeviceFilters.tsx src/components/Pending/PendingDevices.tsx
```

结果：

```text
Checked 4 files in 9ms. No fixes applied.
exit code 0
```

### 3.5 现有 Bun 测试

命令：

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

## 4. 未执行验证

- 未运行 Playwright 组件/E2E 测试。本阶段没有接入 Devices 路由或真实数据查询，现有 Playwright 套件面向完整应用流程，运行它需要额外服务与数据状态；本次按任务边界没有扩大测试体系。
- 未运行 Build、Dev Server 或浏览器截图验证。任务要求的静态验证和行为探针已经执行；本阶段没有页面集成改动。
- 未运行后端测试。本次没有修改后端、数据库、OpenAPI 或生成的 API Client。

## 5. 最终结论

四个目标源文件已完成，并与现有 API Client、DataTable 列类型、Badge/Select/Input/Table/Skeleton 组件风格保持一致。

分类字段的 `undefined` 和空数组均有安全回退；普通用户严格看不到操作列，只有 `is_superuser === true` 的 superuser 才得到禁用占位操作列；Select 全部使用 `"all"` 哨兵值，没有空字符串选项；分类加载失败不会阻塞其他筛选控件。

本次工作严格停留在 Devices 基础组件阶段，未继续实现数据请求、分页或筛选联动。
