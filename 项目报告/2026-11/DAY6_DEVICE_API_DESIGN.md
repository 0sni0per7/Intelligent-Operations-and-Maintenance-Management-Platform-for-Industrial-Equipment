# Day 6 Phase 3A：设备管理 API 架构设计

> 分析日期：2026-11-13
>
> 性质：只读架构分析。
>
> 本次未修改代码，未连接数据库，未运行测试，未执行 Git 操作。以下“推荐设计”不代表已实现。

## 1. 核心结论

当前项目已有完整的 Device/DeviceCategory CRUD、Schema、业务异常和认证依赖，但还没有设备和分类 API 路由。

推荐新增：

- `backend/app/api/routes/devices.py`
- `backend/app/api/routes/device_categories.py`
- 一个共享的 Device 异常映射模块

并修改：

- `backend/app/api/main.py`：注册两个新路由

不需要修改 `backend/app/main.py`。根应用已经统一挂载 `/api/v1` 前缀。

## 2. 当前项目事实

### 2.1 API 路由组织

当前路由文件：

```text
backend/app/api/routes/items.py
backend/app/api/routes/login.py
backend/app/api/routes/private.py
backend/app/api/routes/users.py
backend/app/api/routes/utils.py
```

路由实例均使用：

```python
router = APIRouter(prefix="/...", tags=["..."])
```

依据：`backend/app/api/routes/items.py:10`、`backend/app/api/routes/users.py:29`。

### 2.2 路由注册与 API 前缀

- `backend/app/api/main.py:3-10` 导入并注册 Items/Users/Login 等路由。
- `backend/app/main.py:21-35` 创建 FastAPI app，并统一使用 `settings.API_V1_STR`。
- 当前 API 前缀为 `/api/v1`。

因此新增路由应以 `/devices`、`/device-categories` 作为 `APIRouter.prefix`，不需要手动重复 `/api/v1`。

### 2.3 Session 与认证依赖

实际依赖：

- `SessionDep = Annotated[Session, Depends(get_db)]`
- `CurrentUser = Annotated[User, Depends(get_current_user)]`
- `get_current_active_superuser()`

依据：`backend/app/api/deps.py:21-55`。

重要事实：

- 当前项目**没有** `get_current_active_user` 这个具体依赖。
- `get_current_user()` 已经检查：
  - JWT 是否有效；
  - User 是否存在；
  - User 是否 `is_active=True`。
- 因此 `CurrentUser` 就是当前项目实际使用的“已认证且已启用用户”依赖。
- 管理员实际依赖名为 `get_current_active_superuser`。

### 2.4 Item API 模式

Item 路由：

- 列表和详情使用 `CurrentUser`。
- 创建、更新、删除直接操作 Session。
- 权限按 Item owner 或 superuser 判断。
- 列表使用 `skip=0`、`limit=100`。
- 返回 `{data, count}`。

依据：`backend/app/api/routes/items.py:13-113`。

Device API 不应复制 Item 的 owner 判断，因为 Device 权限规则是“所有 active 用户可读，只有管理员可写”。

### 2.5 User API 管理员依赖模式

管理员写接口使用：

```python
dependencies=[Depends(get_current_active_superuser)]
```

依据：`backend/app/api/routes/users.py:54-56`、`backend/app/api/routes/users.py:182-186`、`backend/app/api/routes/users.py:214`。

Device 写接口应复用这一依赖。

### 2.6 当前异常处理

当前项目没有统一业务异常处理器。路由直接抛出 FastAPI `HTTPException`。

现有约定：

- 404：资源不存在。
- 403：权限不足或无效 JWT。
- 400：部分业务失败或 inactive user。
- 409：User email 冲突。
- 422：Pydantic 校验错误。

依据：`backend/app/api/routes/items.py`、`backend/app/api/routes/users.py`、`backend/app/api/deps.py`。

### 2.7 Device/DeviceCategory CRUD 已存在

可复用的实际 CRUD：

| 功能 | CRUD 方法 |
|---|---|
| Device 单项 | `get_device()` |
| Device 编号查询 | `get_device_by_code()` |
| Device 列表 | `list_devices()` |
| Device 创建 | `create_device()` |
| Device 更新 | `update_device()` |
| Device 删除 | `delete_device()` |
| Category 单项 | `get_device_category()` |
| Category 列表 | `list_device_categories()` |
| Category 创建 | `create_device_category()` |
| Category 更新 | `update_device_category()` |
| Category 删除 | `delete_device_category()` |

依据：`backend/app/crud.py:113-451`。

业务异常：

- `DeviceCodeConflict`
- `ResponsibleUserUnavailable`
- `DeviceCategoriesNotFound`
- `DeviceCategoryInUse`
- `DeviceCategoryNameConflict`

依据：`backend/app/errors.py:4-36`。

### 2.8 当前 Device Schema

请求：

- `DeviceCreate`
- `DeviceUpdate`
- `DeviceCategoryCreate`
- `DeviceCategoryUpdate`

响应：

- `DevicePublic`
- `DevicesPublic`
- `DeviceCategoryPublic`
- `DeviceCategoriesPublic`
- `Message`

依据：`backend/app/models.py:189-365`。

`DevicePublic` 当前：

- 包含基础设备字段；
- 包含 `responsible_user_id`；
- 包含 `categories`；
- 不直接暴露 User ORM 对象或敏感字段。

`DeviceCategoryPublic` 不包含 `devices` 反向集合。

### 2.9 测试基础

现有 fixtures：

- `client`
- `db`
- `superuser_token_headers`
- `normal_user_token_headers`

依据：`backend/tests/conftest.py:133-175`。

API 测试使用真实路由 + TestClient + 隔离 PostgreSQL Session。参考：`backend/tests/api/routes/test_items.py`。

### 2.10 OpenAPI Client 生成机制

- 后端 OpenAPI URL：`/api/v1/openapi.json`。
- 根脚本：`scripts/generate-client.sh`。
- 生成步骤：
  1. 在 `backend` 中导入 app 并生成 OpenAPI JSON；
  2. 将 JSON 放到 `frontend/openapi.json`；
  3. 执行 `bun run --filter frontend generate-client`；
  4. 执行项目 lint。
- 前端生成配置：`frontend/openapi-ts.config.ts`。
- SDK 生成器：`@hey-api/openapi-ts`。

依据：`scripts/generate-client.sh:6-11`、`frontend/openapi-ts.config.ts:1-21`、`frontend/package.json:11`、`frontend/package.json:52`。

当前生成的 Client 没有 Device 服务。依据：

- `frontend/src/client/index.ts` 仅导出 Items/Login/Private/Users/Utils Service。
- `frontend/src/client/sdk.gen.ts` 没有 Device 相关方法。

## 3. 推荐新增文件

### 3.1 Device 路由

新增：

```text
backend/app/api/routes/devices.py
```

```python
router = APIRouter(prefix="/devices", tags=["devices"])
```

### 3.2 DeviceCategory 路由

新增：

```text
backend/app/api/routes/device_categories.py
```

```python
router = APIRouter(prefix="/device-categories", tags=["device-categories"])
```

### 3.3 共享异常映射

推荐新增：

```text
backend/app/api/device_errors.py
```

职责：

- 将 `DeviceCRUDError` 子类转换为 `HTTPException`。
- 不在 CRUD 层引入 FastAPI。
- 避免 `devices.py` 与 `device_categories.py` 重复写状态码映射。

### 3.4 路由注册

修改：

```text
backend/app/api/main.py
```

导入并注册：

```python
from app.api.routes import device_categories, devices

api_router.include_router(devices.router)
api_router.include_router(device_categories.router)
```

不需要修改：

- `backend/app/main.py`
- `backend/app/api/routes/__init__.py`

## 4. 推荐接口设计

### 4.1 Device

| 方法与路径 | 请求 | 响应 | 权限 |
|---|---|---|---|
| `GET /api/v1/devices/` | Query 参数 | `DevicesPublic` | active user |
| `GET /api/v1/devices/{device_id}` | UUID path | `DevicePublic` | active user |
| `POST /api/v1/devices/` | `DeviceCreate` | `DevicePublic` | superuser |
| `PUT /api/v1/devices/{device_id}` | `DeviceUpdate` | `DevicePublic` | superuser |
| `DELETE /api/v1/devices/{device_id}` | UUID path | `Message` | superuser |

### 4.2 DeviceCategory

| 方法与路径 | 请求 | 响应 | 权限 |
|---|---|---|---|
| `GET /api/v1/device-categories/` | 分页 Query | `DeviceCategoriesPublic` | active user |
| `GET /api/v1/device-categories/{category_id}` | UUID path | `DeviceCategoryPublic` | active user |
| `POST /api/v1/device-categories/` | `DeviceCategoryCreate` | `DeviceCategoryPublic` | superuser |
| `PUT /api/v1/device-categories/{category_id}` | `DeviceCategoryUpdate` | `DeviceCategoryPublic` | superuser |
| `DELETE /api/v1/device-categories/{category_id}` | UUID path | `Message` | superuser |

### 4.3 状态码约定

建议与现有 Item/User 接口保持一致：

- 成功查询、创建、更新、删除：200。
- 资源不存在：404。
- 普通用户写操作：403。
- 未认证：401。
- Pydantic/Schema 校验失败：422。
- 业务冲突：409 或 422。

当前项目 POST 成功返回 200，不返回 201。Phase 3B 若改为 201，应作为项目统一 API 约定讨论，不要只对 Device 例外。

## 5. Device 列表参数

### 5.1 推荐参数

| 参数 | 类型 | 默认 | 说明 |
|---|---|---:|---|
| `skip` | int | 0 | 建议 `ge=0` |
| `limit` | int | 100 | 建议 `ge=1, le=100` |
| `status` | `DeviceStatus \| None` | None | 状态过滤 |
| `category_id` | UUID \| None | None | 分类过滤 |
| `responsible_user_id` | UUID \| None | None | 负责人过滤 |
| `device_code` | str \| None | None | 精确编号过滤 |

推荐使用 FastAPI `Query`：

```python
skip: int = Query(default=0, ge=0)
limit: int = Query(default=100, ge=1, le=100)
```

### 5.2 过滤实现

路由仅解析参数，然后调用：

```python
crud.list_devices(...)
```

CRUD 已支持：

- status；
- category_id；
- responsible_user_id；
- device_code；
- skip/limit；
- 分类预加载；
- 分类 join 的 distinct 和 count distinct。

设备编号在 CRUD 内统一执行规范化。

### 5.3 分类列表参数

当前 CRUD 支持：

- `skip`
- `limit`

建议与 Device 一样增加 Query 边界。

当前没有分类名称过滤要求；若前端需要搜索，可在后续新增 `name` 或 `q`，不要在 Phase 3B 擅自扩展。

## 6. 权限设计

### 6.1 读取权限

所有 Device 和 Category 读取接口使用：

```python
_current_user: CurrentUser
```

或：

```python
dependencies=[Depends(get_current_user)]
```

两种方式都会执行当前已有的 active User 校验。

推荐端点参数使用 `_current_user: CurrentUser`，避免未使用变量触发 Ruff，同时明确接口需要认证。

### 6.2 写入权限

创建、更新、删除 Device/Category 均使用：

```python
@router.post(
    "/",
    dependencies=[Depends(get_current_active_superuser)],
    response_model=DevicePublic,
)
```

不要在 Device 路由中重新实现 `current_user.is_superuser` 判断。

### 6.3 实际依赖名称

- 活跃用户：`CurrentUser` / `get_current_user`
- 管理员：`get_current_active_superuser`

没有 `get_current_active_user`，不要新增重复依赖。

## 7. CRUD 异常到 HTTP 的映射

推荐映射：

| CRUD 异常 | HTTP | 推荐 detail |
|---|---:|---|
| `DeviceCodeConflict` | 409 | `Device code already exists` |
| `ResponsibleUserUnavailable` | 422 | `Responsible user does not exist or is inactive` |
| `DeviceCategoriesNotFound` | 422 | `One or more device categories do not exist` |
| `DeviceCategoryInUse` | 409 | `Device category is still referenced by devices` |
| `DeviceCategoryNameConflict` | 409 | `Device category name already exists` |
| Device 资源不存在 | 404 | `Device not found` |
| Category 资源不存在 | 404 | `Device category not found` |

### 7.1 为什么负责人不可用使用 422

请求中的 `responsible_user_id` 是有效 UUID，但不满足“存在且 active”的语义条件，属于不可处理的请求实体，适合 422。

如果团队更希望 404，需要统一约定“请求体引用不存在”的状态码。当前推荐 422。

### 7.2 为什么分类 ID 不存在使用 422

`category_ids` 是请求体关联数据，不是 URL 路径资源。请求体引用了不存在的分类，推荐 422。

### 7.3 冲突使用 409

以下属于资源状态冲突：

- Device 编号重复；
- Category 名称重复；
- 删除仍被引用的 Category。

推荐 409。

### 7.4 未知异常

路由不应捕获所有 Exception 并改成 400/500 detail。CRUD 已负责 rollback；未知异常继续交给 FastAPI/Sentry/服务器日志处理。

## 8. API 层如何避免重复业务逻辑

路由应只做：

1. FastAPI 参数绑定。
2. 调用认证/管理员依赖。
3. 调用 CRUD。
4. 404 判断。
5. 将领域异常映射为 HTTP。
6. 返回 ORM/Message。

不应在路由中重写：

- 设备编号规范化；
- 唯一性检查；
- 负责人 active 查询；
- 分类存在性检查；
- Device/Link 事务；
- Category 引用检查；
- 分类名称唯一冲突识别；
- commit/rollback。

这些均已存在于 CRUD 层。

## 9. 推荐路由调用结构

### 9.1 Device 列表

```text
Query 参数
  -> _current_user: CurrentUser
  -> crud.list_devices(...)
  -> DevicesPublic(data, count)
```

### 9.2 Device 创建/更新

```text
管理员依赖
  -> DeviceCreate/DeviceUpdate
  -> try crud.create_device/update_device
  -> except DeviceCRUDError -> device_error_to_http()
  -> DevicePublic
```

### 9.3 Device 删除

```text
管理员依赖
  -> crud.get_device()
  -> 不存在 -> 404
  -> crud.delete_device()
  -> Message
```

### 9.4 Category 创建/更新

```text
管理员依赖
  -> DeviceCategoryCreate/Update
  -> try CRUD
  -> 分类名称冲突 -> 409
  -> DeviceCategoryPublic
```

### 9.5 Category 删除

```text
管理员依赖
  -> crud.get_device_category()
  -> 不存在 -> 404
  -> try crud.delete_device_category()
  -> DeviceCategoryInUse -> 409
  -> Message
```

## 10. API 测试计划

### 10.1 认证与权限矩阵

每个写接口至少覆盖：

| 角色 | 预期 |
|---|---|
| 匿名 | 401 |
| 普通 active user | 403 |
| superuser | 成功 |

每个读接口至少覆盖：

| 角色 | 预期 |
|---|---|
| 匿名 | 401 |
| 普通 active user | 200 |
| superuser | 200 |

补充：

- 无效 JWT：当前依赖返回 403。
- inactive user：当前依赖返回 400。

### 10.2 Device API 测试

- 管理员创建最小 Device。
- 编号小写创建后返回大写。
- 重复编号返回 409。
- 不存在负责人返回 422。
- inactive 负责人返回 422。
- 不存在分类返回 422。
- 多分类创建并返回 categories。
- 列表分页。
- 状态过滤。
- 分类过滤。
- 负责人过滤。
- 小写 device_code 查询命中大写存储值。
- 详情 200/404。
- 更新普通字段。
- 更新编号。
- 更新负责人为 active/null。
- 更新 inactive 负责人返回 422。
- `category_ids` 未传、`[]`、非空。
- 删除成功、404、普通用户 403、匿名 401。

### 10.3 DeviceCategory API 测试

- 创建成功。
- 名称首尾空格规范化。
- 重复名称返回 409。
- 更新重复名称返回 409。
- 保留当前名称更新 description 成功。
- 列表分页。
- 详情 200/404。
- 更新成功。
- 删除未引用分类成功。
- 删除被引用分类返回 409。
- 普通用户写操作 403。
- 匿名写操作 401。

### 10.4 OpenAPI 测试

建议增加轻量 smoke test：

- `/api/v1/devices/` 方法已出现在 OpenAPI。
- `/api/v1/device-categories/` 方法已出现在 OpenAPI。
- security scheme 存在于这些操作。
- 响应 schema 为 DevicePublic/DeviceCategoriesPublic。

## 11. OpenAPI 与前端 Client

### 11.1 是否需要更新

需要。

新增路由后后端 OpenAPI 会变化，当前前端 Client 没有 Device 服务。

### 11.2 更新方式

在项目根目录执行：

```text
bash ./scripts/generate-client.sh
```

脚本会：

1. 导入 `app.main`；
2. 生成 `app.openapi()`；
3. 写入 `frontend/openapi.json`；
4. 运行 `bun run --filter frontend generate-client`；
5. 运行项目 lint。

### 11.3 预期生成的 Client

根据现有 tags 分组策略：

- Device tags `["devices"]` -> 预期 `DevicesService`
- Category tags `["device-categories"]` -> 预期 `DeviceCategoriesService`

实际类名必须在生成后检查 `frontend/src/client/sdk.gen.ts` 和 `index.ts`。

### 11.4 生成前检查

- 后端路由已注册。
- OpenAPI 操作 ID 唯一。
- tags 不为空，因为 `custom_generate_unique_id()` 使用 `route.tags[0]`。
- 前端生成后运行 TypeScript/Biome 检查。

## 12. 当前架构风险

### 12.1 领域异常到 HTTP 的映射分散风险

如果两个路由文件各写一套状态码映射，后续可能不一致。

建议使用共享映射模块。

### 12.2 Item 路由直接写 Session 的模式不应复制

Item 创建/更新逻辑直接位于路由，而 Device 已有完整 CRUD。Device API 必须调用 CRUD，避免出现双实现。

### 12.3 POST 状态码不统一

现有项目 POST 成功为 200，而 REST 常见是 201。建议保持项目现状 200。

### 12.4 未处理 IntegrityError

CRUD 会把已知唯一/FK 冲突转换为领域异常；未知 IntegrityError 仍会向上抛出，最终成为 500。不要通过宽泛 `except Exception` 隐藏未知数据库问题。

### 12.5 列表返回 categories 的响应体积

DevicePublic 包含 categories。分页限制为 100 可控制响应大小。若未来分类很多，可改为分类摘要或独立接口。

### 12.6 负责人仅返回 ID

当前 DevicePublic 只有 `responsible_user_id`，没有负责人姓名。前端如果需要姓名，需要设计安全的用户摘要 Schema，不能直接暴露 UserPublic 的 email 等不必要字段。

## 13. 需要用户确认的事项

1. 负责人不存在/未启用是否统一返回 422。
2. `category_ids` 中分类不存在是否统一返回 422。
3. 设备/分类 POST 成功是否继续使用 200，而不是 201。
4. 列表是否需要设备名称模糊搜索；当前需求只要求状态、分类、负责人、编号。
5. DevicePublic 是否需要安全的负责人摘要，而不只是 `responsible_user_id`。
6. 分类列表是否只需要分页，还是还需要名称搜索。
7. 是否需要专用分类绑定/解绑端点；当前设计使用 POST/PUT 中的 `category_ids`。

## 14. 推荐路由设计总结

新增：

```text
GET    /api/v1/devices/
GET    /api/v1/devices/{device_id}
POST   /api/v1/devices/
PUT    /api/v1/devices/{device_id}
DELETE /api/v1/devices/{device_id}

GET    /api/v1/device-categories/
GET    /api/v1/device-categories/{category_id}
POST   /api/v1/device-categories/
PUT    /api/v1/device-categories/{category_id}
DELETE /api/v1/device-categories/{category_id}
```

路由文件：

- `devices.py`
- `device_categories.py`

注册：

- 修改 `backend/app/api/main.py`

异常映射：

- 新增共享 `backend/app/api/device_errors.py`

## 15. 权限设计总结

- 所有查询：`CurrentUser`，即实际 `get_current_user` 依赖。
- 所有写操作：`Depends(get_current_active_superuser)`。
- 不新增不存在的 `get_current_active_user`。
- 不在 Device 路由复制 superuser 判断。

## 16. Phase 3B 实施顺序

1. 确认第 13 节的状态码和响应决策。
2. 新增共享 Device 异常映射模块。
3. 实现 `devices.py`，只调用现有 CRUD。
4. 实现 `device_categories.py`，只调用现有 CRUD。
5. 在 `backend/app/api/main.py` 注册两个 router。
6. 增加 Device/Category API 测试和权限矩阵测试。
7. 增加 OpenAPI smoke test。
8. 运行 Ruff、Mypy 和隔离 PostgreSQL 测试。
9. 后端 API 稳定后执行 `bash ./scripts/generate-client.sh`。
10. 检查生成 Service、类型和前端 lint 结果。

本次只完成架构设计，没有实现 API 路由或修改任何代码。
