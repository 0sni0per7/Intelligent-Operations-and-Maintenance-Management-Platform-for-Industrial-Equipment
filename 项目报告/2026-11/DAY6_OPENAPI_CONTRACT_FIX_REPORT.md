# Day 6 Phase 3B-2：OpenAPI 契约修复报告

> 实施日期：2026-11-13
>
> 范围：Device/DeviceCategory OpenAPI Schema、错误响应声明和契约测试。
>
> 结果：契约专项测试 13 passed；完整隔离测试 137 passed；总覆盖率 93%。

## 1. 修改文件

| 状态 | 文件 | 修改原因 |
|---|---|---|
| 修改 | `backend/app/models.py` | 修正 Update Schema nullable、DevicePublic.status required、category_ids description |
| 修改 | `backend/app/api/device_errors.py` | 增加统一错误响应 Schema 和 per-route responses 构造 |
| 修改 | `backend/app/api/routes/devices.py` | 声明错误响应、device_code Query maxLength |
| 修改 | `backend/app/api/routes/device_categories.py` | 声明错误响应 |
| 新增 | `backend/tests/api/test_openapi_contract.py` | OpenAPI contract tests |
| 修改 | `backend/tests/api/routes/test_devices.py` | 运行时 null、负责人和分类语义测试 |
| 修改 | `backend/tests/api/routes/test_device_categories.py` | name null 与 description null 行为测试 |
| 新增 | `项目报告/2026-11/DAY6_OPENAPI_CONTRACT_FIX_REPORT.md` | 本报告 |

没有修改：

- SQLModel 数据库表结构。
- Alembic migration。
- CRUD 业务逻辑。
- API 运行时状态码和错误文案。
- 前端或 API Client。
- Docker、Compose、CI。

## 2. Update Schema nullable 修复

### 2.1 当前 Pydantic 版本

当前 Pydantic 版本：

```text
2.13.5
```

采用 `pydantic.json_schema.SkipJsonSchema[None]`。

原因：

- Python 类型仍允许字段被省略；
- 显式 null 仍进入现有 model validator；
- JSON Schema 不再把 null 作为合法类型；
- 不改变运行时拒绝 null 的行为。

### 2.2 DeviceUpdate

修复前：

```json
"status": {
  "anyOf": [
    {"$ref": "#/components/schemas/DeviceStatus"},
    {"type": "null"}
  ]
}
```

修复后：

```json
"device_code": {
  "type": "string",
  "maxLength": 64,
  "minLength": 1
}
```

同样修复：

- `DeviceUpdate.name`
- `DeviceUpdate.status`

`responsible_user_id` 仍为 UUID 或 null。

### 2.3 DeviceCategoryUpdate

修复前 name 为 string/null。

修复后：

```json
"name": {
  "type": "string",
  "maxLength": 255,
  "minLength": 1
}
```

`description` 保持 nullable，因为当前运行时允许 `description=null`。

## 3. DevicePublic.status required

`DevicePublic` 显式覆盖：

```python
status: DeviceStatus
```

修复后：

```text
DevicePublic.required = [
  "device_code",
  "name",
  "status",
  "id",
  "created_at",
  "updated_at"
]
```

`DeviceCreate.status` 仍默认 `idle`，没有被修改。

运行时 Device 响应结构未变化，仅修正 OpenAPI required 元数据。

## 4. 错误响应 Schema

`backend/app/api/device_errors.py` 新增：

- `ErrorDetail`，结构为 `{detail: string}`。
- `ValidationErrorItem`。
- `ValidationErrorDetail`，结构为 `{detail: ValidationErrorItem[]}`。
- `ValidationOrBusinessError = ValidationErrorDetail | ErrorDetail`。
- `device_error_responses()` 按路由生成 responses。

### 4.1 401/403

所有 Device/Category 操作声明：

- 401：未认证。
- 403：无效凭证或权限不足。

响应 Schema：`ErrorDetail`。

### 4.2 404

以下操作声明 404：

- Device 详情、更新、删除。
- Category 详情、更新、删除。

响应 Schema：`ErrorDetail`。

### 4.3 409

声明 409 的操作：

- Device 创建、更新：编号冲突。
- Category 创建、更新：名称冲突。
- Category 删除：仍被 Device 引用。

响应 Schema：`ErrorDetail`。

### 4.4 422

Device 创建和更新声明：

```text
anyOf:
  - ValidationErrorDetail
  - ErrorDetail
```

这同时表达：

- FastAPI 自动请求校验错误：detail 为数组。
- Device 业务规则错误：detail 为字符串。

其他操作保留 FastAPI 自动生成的 422 schema。

## 5. 修复前后 OpenAPI 差异

### 5.1 错误响应

修复前：

- Device POST/PUT：200、422。
- Device GET/DELETE：200、422。
- Category 操作：200、422。

修复后示例：

```text
POST /api/v1/devices/
200, 401, 403, 409, 422

PUT /api/v1/devices/{device_id}
200, 401, 403, 404, 409, 422

DELETE /api/v1/device-categories/{category_id}
200, 401, 403, 404, 409, 422
```

### 5.2 Update nullable

修复前：

- `device_code/name/status/name(update)` 包含 null。

修复后：

- 上述字段不再 nullable。
- `responsible_user_id` 和 `category description` 仍 nullable。

### 5.3 DevicePublic.status

修复前：

- status 不在 required。

修复后：

- status 在 required。

### 5.4 device_code Query

修复前：

- 任意 string。

修复后：

- string，maxLength 64，nullable。

### 5.5 category_ids description

修复后 description：

```text
Omit to preserve existing categories; an empty array clears all categories;
a non-empty array replaces the category set.
```

## 6. 新增测试

### 6.1 OpenAPI contract tests

文件：`backend/tests/api/test_openapi_contract.py`

覆盖：

1. 10 个接口全部存在。
2. 10 个 operationId 唯一。
3. 所有接口包含 OAuth2PasswordBearer security。
4. 6 个写接口声明 403。
5. 所有接口声明 401。
6. 对应详情/更新/删除操作声明 404。
7. 对应冲突操作声明 409。
8. Device 创建/更新的 422 同时包含 validation 和 business error schema。
9. DeviceUpdate `device_code/name/status` 不 nullable。
10. responsible_user_id 仍 nullable。
11. DeviceCategoryUpdate.name 不 nullable，description nullable。
12. DevicePublic.status required。
13. device_code Query maxLength=64。
14. category_ids description 正确。

### 6.2 API 运行时行为

新增：

- DeviceUpdate `device_code/name/status` 显式 null 返回 422。
- Device 更新时省略 category_ids 保留原分类。
- `responsible_user_id=null` 成功解除负责人。
- `category_ids=[]` 成功清空分类。
- DeviceCategoryUpdate.name=null 返回 422。
- DeviceCategoryUpdate.description=null 返回 200。

## 7. TDD RED

实现前运行：

```text
uv run pytest tests/api/test_openapi_contract.py \
  tests/api/routes/test_devices.py::test_update_device_rejects_null_for_non_nullable_fields \
  tests/api/routes/test_devices.py::test_update_device_relationship_semantics \
  tests/api/routes/test_device_categories.py::test_update_device_category_name_null_is_rejected_but_description_null_allowed \
  -q
```

结果：

```text
7 failed, 6 passed
```

失败项主要集中在：

- 缺少 401/403/404/409 responses；
- business 422 schema；
- Update nullable；
- DevicePublic.status required；
- device_code maxLength；
- category_ids description。

## 8. 修复后测试

专项测试：

```text
13 passed, 2 warnings in 1.19s
```

完整隔离测试：

```text
137 passed, 2 warnings in 19.77s
```

总覆盖率：

```text
93%
```

关键覆盖率：

- `app/models.py`：98%
- `app/api/device_errors.py`：97%
- Device routes：95%
- Category routes：100%

## 9. 静态检查

Ruff：

```text
All checks passed!
```

格式：

```text
7 files already formatted
```

Mypy：

```text
Success: no issues found in 7 source files
```

## 10. 运行时行为兼容性

运行行为保持不变：

- 显式 null 更新仍返回 422。
- 负责人 null 仍可解除负责人。
- category_ids 省略仍保留分类。
- category_ids=[] 仍清空分类。
- Category description null 仍允许。
- POST 成功仍返回 200。
- 业务错误文案和状态码未改变。
- DevicePublic 返回结构未改变。

OpenAPI 修复只改变了文档契约和兼容 Schema 类型元数据。

## 11. 未解决问题和风险

| 项目 | 状态 |
|---|---|
| Update nullable contract | 已修复 |
| DevicePublic.status required | 已修复 |
| 401/403/404/409 responses | 已修复 |
| 双 422 结构 | 已修复 |
| device_code maxLength | 已修复 |
| category_ids description | 已修复 |
| 前端 Client | 按任务要求未生成 |
| FastAPI TestClient warning | 现有依赖提示 |
| 缺少 `backend/app/frontend` warning | 现有应用静态目录提示 |

没有发现需要进行 CRUD、模型表结构或数据库迁移修改的阻塞问题。

## 12. 实际执行命令

RED：

```text
uv run pytest tests/api/test_openapi_contract.py ... -q
```

专项测试：

```text
uv run pytest tests/api/test_openapi_contract.py ... -q
```

完整测试：

```text
uv run python scripts/run_isolated_tests.py
```

Ruff：

```text
ruff check --config backend/pyproject.toml <changed-files>
```

格式：

```text
ruff format --check --config backend/pyproject.toml <changed-files>
```

Mypy：

```text
mypy --explicit-package-bases <changed-python-files>
```

OpenAPI 修复后内存验证已完成，未写 OpenAPI 文件。

## 13. 范围合规

- 未修改数据库表结构。
- 未修改 Alembic migration。
- 未修改 CRUD 业务逻辑。
- 未修改运行状态码或错误文案。
- 未修改前端。
- 未生成 API Client。
- 未修改 Docker、Compose 或 CI。
- 未执行 Git 写操作。
- 未连接开发数据库。
- 未删除容器或数据卷。

本阶段停止，等待人工审核。
