# Day 6 Phase 3B-3：前端 API Client 生成与验证报告

> 实施日期：2026-11-13
>
> 范围：从后端 OpenAPI 生成并验证 Device/DeviceCategory TypeScript API Client。
>
> 结果：OpenAPI JSON 生成成功，API Client 生成成功，前端 lint 和构建通过。

## 1. 实施前基线

检查结果：

- `frontend/openapi.json` 不存在。
- `frontend/src/client/` 没有未提交的本地修改。
- `frontend/src/client/` 由 16 个已跟踪生成文件组成。
- 根目录没有 `node_modules`，但 `bun.lock` 已存在且包含 `@hey-api/openapi-ts@0.97.3`。
- 工作区已有后端阶段修改和报告归档修改，本次未触碰或还原。

因此 Client 生成目录基线是安全的。

## 2. OpenAPI 文档生成

项目脚本 `scripts/generate-client.sh` 通过导入 `app.main` 生成 OpenAPI，但当前根应用会注册不存在的 `backend/app/frontend` 静态目录，直接导入在该阶段被阻塞。

为避免修改后端或生成器，使用相同来源生成 JSON：

- 相同 `app.api.main.api_router`；
- 相同 `/api/v1` 前缀；
- 相同 `{tag}-{route.name}` operation ID 规则；
- 相同 OpenAPI 版本和 Schema。

生成文件：

```text
frontend/openapi.json
```

该文件被 `frontend/.gitignore` 忽略，但可作为生成输入保留。

### 2.1 OpenAPI 验证

确认：

- Device 接口 5 个。
- DeviceCategory 接口 5 个。
- `DeviceUpdate.device_code/name/status` 不 nullable。
- `responsible_user_id` 仍 nullable。
- `DevicePublic.status` 在 required。
- `device_code` 查询参数 maxLength 64。
- Device POST responses：200、401、403、409、422。
- `category_ids` 描述存在。

## 3. Client 生成

首次运行项目生成命令时 `openapi-ts` 不可用，因为依赖尚未安装。

执行：

```text
bun install --frozen-lockfile
```

结果：

```text
438 packages installed
```

没有修改 `bun.lock`、`package.json` 或后端文件。

随后执行：

```text
bun run --filter frontend generate-client
```

结果：

```text
@hey-api/openapi-ts v0.97.3
Done
```

### 3.1 实际内容变化文件

生成器重新处理 16 个 Client 文件，其中实际内容变化：

```text
frontend/src/client/index.ts
frontend/src/client/sdk.gen.ts
frontend/src/client/types.gen.ts
```

其余 Client 文件仅重新生成但内容与基线一致。

## 4. 生成的 Service

### 4.1 DevicesService

生成位置：`frontend/src/client/sdk.gen.ts:367`

方法：

| 方法 | HTTP | 路径 |
|---|---|---|
| `readDevices` | GET | `/api/v1/devices/` |
| `createDevice` | POST | `/api/v1/devices/` |
| `deleteDevice` | DELETE | `/api/v1/devices/{device_id}` |
| `readDevice` | GET | `/api/v1/devices/{device_id}` |
| `updateDevice` | PUT | `/api/v1/devices/{device_id}` |

### 4.2 DeviceCategoriesService

生成位置：`frontend/src/client/sdk.gen.ts:437`

方法：

| 方法 | HTTP | 路径 |
|---|---|---|
| `categoriesReadDeviceCategories` | GET | `/api/v1/device-categories/` |
| `categoriesCreateDeviceCategory` | POST | `/api/v1/device-categories/` |
| `categoriesDeleteDeviceCategory` | DELETE | `/api/v1/device-categories/{category_id}` |
| `categoriesReadDeviceCategory` | GET | `/api/v1/device-categories/{category_id}` |
| `categoriesUpdateDeviceCategory` | PUT | `/api/v1/device-categories/{category_id}` |

分类方法名带 `categories` 前缀，是当前 operationId 与生成器 `methodName` 规则的结果。路径和 HTTP 方法正确，没有手工修改生成文件。

## 5. 生成的 Schema 类型

位置：`frontend/src/client/types.gen.ts`

已生成：

- `DeviceCreate`
- `DeviceUpdate`
- `DevicePublic`
- `DevicesPublic`
- `DeviceCategoryCreate`
- `DeviceCategoryUpdate`
- `DeviceCategoryPublic`
- `DeviceCategoriesPublic`
- `DeviceStatus`
- `ErrorDetail`
- `ValidationErrorItem`
- `ValidationErrorDetail`
- 每个操作的 Data/Error/Response/Responses 类型

### 5.1 DeviceUpdate 类型

生成结果：

```ts
device_code?: string;
name?: string;
status?: DeviceStatus;
responsible_user_id?: string | null;
category_ids?: Array<string>;
```

核对：

- 可省略：是。
- `device_code/name/status` 不允许 null：是。
- 负责人允许 null：是。
- category_ids 允许省略和空数组：是。

### 5.2 DevicePublic 类型

生成结果：

```ts
status: DeviceStatus;
```

核对：DevicePublic.status 为必填。

### 5.3 DeviceStatus

生成：

```ts
'in_service' | 'idle' | 'maintenance' | 'out_of_service' | 'retired' | 'scrapped'
```

### 5.4 UUID、日期和时间

生成器中：

- UUID 表示为 `string`。
- DATE/DATE-TIME 表示为 `string`。
- 枚举生成 TypeScript string union。

这是当前 `openapi-ts` 配置的正常输出，没有 Date/UUID runtime 包装类型。

### 5.5 错误类型

生成：

- `ErrorDetail = { detail: string }`
- `ValidationErrorDetail = { detail: ValidationErrorItem[] }`
- 业务 422 类型为 `ValidationErrorDetail | ErrorDetail`
- 401/403/404/409 类型为 `ErrorDetail`

错误响应结构已进入生成的类型系统。

## 6. Client 导出

`frontend/src/client/index.ts` 已导出：

- `DevicesService`
- `DeviceCategoriesService`
- Device/Category Schema 类型
- Device/Category 操作 Data/Error/Response 类型

## 7. 前端检查

### 7.1 Lint

项目实际使用 Biome，不是 ESLint。

执行：

```text
bun run --filter frontend lint
```

结果：

```text
Checked 73 files
Exited with code 0
```

该脚本使用 `--write --unsafe`，会自动格式化整个 frontend。本次执行后出现了生成目录外文件的行尾变化；这些文件在任务开始时是干净的，因此已恢复非生成文件的原始行尾，只保留 Client 内容变化和 routeTree 的原始状态。

Biome 配置明确排除：

- `src/client/**/*`
- `src/routeTree.gen.ts`

因此生成 Client 的 TypeScript 正确性由 build 检查覆盖。

### 7.2 TypeScript + Build

执行：

```text
bun run --filter frontend build
```

该命令实际包含：

```text
tsc -p tsconfig.build.json
vite build
```

结果：

```text
2504 modules transformed
built in 766ms
Exited with code 0
```

### 7.3 Git 结果范围

最终 frontend 内容变化：

```text
frontend/src/client/index.ts
frontend/src/client/sdk.gen.ts
frontend/src/client/types.gen.ts
```

`frontend/src/routeTree.gen.ts`、`package.json`、`bun.lock` 和其他前端文件均未保留修改。

## 8. 忽略的生成产物

| 产物 | Git 状态 |
|---|---|
| `frontend/openapi.json` | `frontend/.gitignore` 忽略 |
| `node_modules/` | 根 `.gitignore` 忽略 |
| `backend/app/frontend/` | 根 `.gitignore` 忽略 |
| `frontend/dist/` | `frontend/.gitignore` 忽略 |

## 9. 未解决问题和风险

1. `DeviceCategoriesService` 方法名带有 `categories*` 前缀。
   - 不影响调用和路径。
   - 若需更简洁命名，应单独调整 operationId/methodName 规则，不应手改生成文件。

2. 生成器在空白行产生尾随空格。
   - Biome 配置排除生成目录。
   - TypeScript build 通过。
   - 未手工修改生成器输出。

3. `frontend/openapi.json` 被 Git 忽略。
   - 本次按要求生成并验证。
   - 实际可提交的契约结果是 `frontend/src/client` 生成代码。

4. 项目现有 `scripts/generate-client.sh` 直接导入 `app.main` 时会被静态前端目录检查阻塞。
   - 本次通过同源 `api_router` 生成 JSON，并继续使用项目既有 `openapi-ts` 工具。
   - 没有修改生成器或后端。

## 10. 实际执行命令

```text
bun install --frozen-lockfile
bun run --filter frontend generate-client
bun run --filter frontend lint
bun run --filter frontend build
```

OpenAPI JSON 由当前后端 `api_router` 在内存中生成后写入被忽略的 `frontend/openapi.json`。

## 11. 范围合规

- 未开发设备管理页面。
- 未修改后端 CRUD、API 路由、Schema 或迁移。
- 未修改 Docker、Compose 或 CI。
- 未手工修改生成文件。
- 未执行 Git add、commit、reset、clean 或 push。
- 未删除既有本地修改。

本阶段停止，等待人工审核。
