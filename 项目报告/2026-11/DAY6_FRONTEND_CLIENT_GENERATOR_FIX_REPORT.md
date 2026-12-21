# Day 6 Phase 3B-4：前端 API Client 生成流程修复报告

> 实施日期：2026-11-13
>
> 目标：修复 `scripts/generate-client.sh` 因 `backend/app/frontend` 不存在而无法导入 `app.main` 的问题。
>
> 结果：完整生成脚本可执行，OpenAPI JSON 和 TypeScript Client 成功生成，前端 lint/build 通过。

## 1. 原问题及原因

原脚本直接执行：

```text
import app.main
app.main.app.openapi()
```

`backend/app/main.py` 在模块导入时会立即调用：

```python
app.frontend("/", directory=FRONTEND_DIR)
```

但 `backend/app/frontend/` 在构建前不存在，FastAPI 静态目录检查使导入失败。

这不是 OpenAPI 契约问题，而是生成脚本复用了包含静态前端注册的完整应用入口。

## 2. 修改文件

| 状态 | 文件 | 修改理由 |
|---|---|---|
| 新增 | `backend/app/api/openapi.py` | 提供不注册静态前端的 OpenAPI app 工厂和共享 operationId 函数 |
| 新增 | `backend/scripts/generate_openapi.py` | 将当前 OpenAPI 输出到 stdout |
| 修改 | `backend/app/main.py` | 改用共享 `custom_generate_unique_id` |
| 修改 | `scripts/generate-client.sh` | 改为执行专用 OpenAPI 生成脚本 |
| 修改 | `frontend/src/client/index.ts` | 重新生成的 Client 导出 |
| 修改 | `frontend/src/client/sdk.gen.ts` | 重新生成的 Service |
| 修改 | `frontend/src/client/types.gen.ts` | 重新生成的 Schema 类型 |
| 新增 | `项目报告/2026-11/DAY6_FRONTEND_CLIENT_GENERATOR_FIX_REPORT.md` | 本报告 |

`frontend/openapi.json` 被重新生成，但该文件由 `frontend/.gitignore` 忽略。

没有修改：

- API 路由业务逻辑。
- CRUD。
- 数据库模型或 migration。
- Schema 或响应契约。
- `openapi-ts.config.ts`。
- Docker、Compose、CI。

## 3. 修复后的生成方式

### 3.1 OpenAPI app 工厂

位置：`backend/app/api/openapi.py:8-20`

提供：

- `custom_generate_unique_id()`：保持原 `{tag}-{route.name}` 规则。
- `create_openapi_app()`：
  - 使用相同 `settings.PROJECT_NAME`；
  - 使用相同 `settings.API_V1_STR`；
  - include 相同 `api_router`；
  - 不注册 CORS 或静态前端。

### 3.2 后端主入口

`backend/app/main.py` 不再自己定义 operationId 函数，而是从共享模块导入。

运行时 FastAPI app 的路径、operationId、Schema 和响应契约均未变化。

### 3.3 OpenAPI 输出脚本

新增：`backend/scripts/generate_openapi.py`

职责：

- 调用 `create_openapi_app().openapi()`；
- 使用 `json.dumps(..., ensure_ascii=False)`；
- 通过 stdout 输出给 shell 重定向。

### 3.4 生成脚本

`scripts/generate-client.sh:7` 已改为：

```text
FASTAPI_ENV=development uv run python scripts/generate_openapi.py > ../openapi.json
```

之后继续使用原有：

```text
mv openapi.json frontend/
bun run --filter frontend generate-client
bun run lint
```

没有替换 `@hey-api/openapi-ts` 或前端生成配置。

## 4. OpenAPI 验证

生成的 `frontend/openapi.json` 包含：

- Device 5 个接口。
- DeviceCategory 5 个接口。

验证结果：

| 项目 | 结果 |
|---|---|
| `DeviceUpdate.status` nullable | false |
| `DeviceUpdate.device_code` nullable | false |
| `DeviceUpdate.name` nullable | false |
| `responsible_user_id` nullable | true |
| `DevicePublic.status` required | true |
| Device POST responses | 200、401、403、409、422 |
| Device POST operationId | `devices-create_device` |
| Category POST operationId | `device-categories-create_device_category` |

OpenAPI 错误响应、双 422 结构、device_code maxLength 和 category_ids description 均保持不变。

现有 OpenAPI contract tests：

```text
10 passed
```

## 5. Client 生成结果

执行：

```text
bash ./scripts/generate-client.sh
```

结果：成功。

随后单独执行：

```text
bun run --filter frontend generate-client
```

结果：成功，4 个输出文件。

最终有实际内容变化的 Client 文件：

```text
frontend/src/client/index.ts
frontend/src/client/sdk.gen.ts
frontend/src/client/types.gen.ts
```

确认存在：

- `DevicesService`
- `DeviceCategoriesService`
- DeviceCreate/DeviceUpdate/DevicePublic/DevicesPublic
- DeviceCategoryCreate/DeviceCategoryUpdate/DeviceCategoryPublic/DeviceCategoriesPublic
- DeviceStatus
- ErrorDetail
- ValidationErrorItem/ValidationErrorDetail

生成的 DeviceUpdate：

```ts
device_code?: string;
name?: string;
status?: DeviceStatus;
responsible_user_id?: string | null;
category_ids?: Array<string>;
```

生成的 DevicePublic：

```ts
status: DeviceStatus;
```

## 6. Lint 和 Build

### 6.1 Lint

执行：

```text
bun run --filter frontend lint
```

结果：

```text
Checked 73 files
Exited with code 0
```

项目使用 Biome，不是 ESLint。

### 6.2 Build

执行：

```text
bun run --filter frontend build
```

结果：

```text
2504 modules transformed
built in 566ms
Exited with code 0
```

包含：

- `tsc -p tsconfig.build.json`
- `vite build`

## 7. Python 静态检查

Ruff：

```text
All checks passed!
```

格式检查：

```text
3 files already formatted
```

Mypy：

```text
Success: no issues found in 3 source files
```

Bash 语法：

```text
shell syntax passed
```

## 8. Git 工作区变化

本任务预期文件：

```text
backend/app/api/openapi.py
backend/app/main.py
backend/scripts/generate_openapi.py
scripts/generate-client.sh
frontend/src/client/index.ts
frontend/src/client/sdk.gen.ts
frontend/src/client/types.gen.ts
```

`frontend/src/routeTree.gen.ts` 是 build 生成副作用，最终内容与基线一致。

`frontend/package.json`、`bun.lock` 和其他前端源文件最终无内容变化。

此前阶段已有后端修改和报告归档仍保留，没有被还原。

## 9. 残余风险

1. 项目 `bun run lint` 使用 `--write --unsafe`。
   - 会修正整个 frontend 的行尾和格式。
   - 当前 Windows CRLF 工作区中会产生大量行尾状态噪音。
   - 本次已恢复非目标任务文件的行尾，仅保留生成的 Client 内容。
   - 未修改 lint 脚本，避免扩大本阶段范围。

2. 生成脚本通过 development 配置读取环境。
   - 现有 `.env` 的占位值会产生配置 warning。
   - warning 不影响 JSON 输出或生成结果。

3. `frontend/openapi.json` 仍是忽略文件。
   - 这是现有 `.gitignore` 规则。
   - 可提交生成结果是 `frontend/src/client`。

## 10. 实际执行命令

```text
bash ./scripts/generate-client.sh
bun run --filter frontend generate-client
bun run --filter frontend lint
bun run --filter frontend build
uv run pytest tests/api/test_openapi_contract.py -q
ruff check ...
ruff format --check ...
mypy ...
bash -n scripts/generate-client.sh
```

## 11. 范围合规

- 未修改数据库模型、迁移或 CRUD。
- 未修改 API 路由、Schema 或业务行为。
- 未开发设备页面。
- 未修改 Docker、Compose 或 CI。
- 未手工修改生成的 TypeScript 文件。
- 未执行 Git add、commit、reset、clean 或 push。
- 未删除 Docker 数据卷。

本阶段停止，等待人工审核。
