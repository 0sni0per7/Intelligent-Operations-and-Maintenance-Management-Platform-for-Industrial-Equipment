# Day 6 Phase 1：设备 CRUD 开发前代码架构分析

> 分析日期：2026-11-12
>
> 分析性质：只读源码与测试架构分析。
>
> 范围：Item CRUD、认证/Session 依赖、路由注册、Device 已实现模型、现有测试夹具。
>
> 本次未修改源代码，未执行 Pytest，未连接数据库，未执行数据库迁移或写入，未读取 `.env` 真实内容。

## 1. 核心结论

当前项目采用简单、直接的 FastAPI + SQLModel 架构：

- 路由负责 HTTP 参数、认证、权限和 `HTTPException`。
- Session 通过依赖注入，每个请求一个 SQLModel `Session`。
- 大部分简单查询直接写在路由中。
- 只有重复使用或需要封装的写操作放在 `backend/app/crud.py`。
- Pydantic/SQLModel Schema 与表模型集中在 `backend/app/models.py`。

Device CRUD 建议继续沿用这一结构，不立即引入完整 Service 框架：

- HTTP、身份认证、权限、状态码：路由层。
- 设备编号规范化、负责人 active 校验、分类存在性、多表事务、分类同步：`crud.py`。
- 请求/响应结构和基础字段校验：`models.py` 中现有 Schema。
- 唯一性、外键、CHECK、级联删除：数据库最终兜底。

Device 比 Item 多出负责人校验和多对多关联，不能简单复制 Item 路由。尤其是“创建设备 + 创建分类关联”必须在一个事务中完成，不能每个小步骤单独 commit。

## 2. 当前项目 CRUD 架构

### 2.1 应用与路由注册

- 根 FastAPI 应用在 `backend/app/main.py:21-35` 创建。
- API 统一挂载在 `settings.API_V1_STR`，当前为 `/api/v1`。
- 业务路由在 `backend/app/api/main.py:6-10` 注册。
- Item 路由实例使用 `APIRouter(prefix="/items", tags=["items"])`。

实际路径示例：

```text
GET  /api/v1/items/
GET  /api/v1/items/{id}
POST /api/v1/items/
PUT  /api/v1/items/{id}
DELETE /api/v1/items/{id}
```

依据：`backend/app/main.py:35`、`backend/app/api/main.py:10`、`backend/app/api/routes/items.py:10`。

### 2.2 Session 管理

`SessionDep` 定义在 `backend/app/api/deps.py:21-26`：

```python
def get_db() -> Generator[Session]:
    with Session(engine) as session:
        yield session

SessionDep = Annotated[Session, Depends(get_db)]
```

特点：

- 每个 HTTP 请求通过依赖注入获得 Session。
- 当前没有显式全局事务中间件。
- 路由和 `crud.py` 直接调用 `session.commit()`、`session.refresh()`。
- 异常时是否显式 rollback 由具体函数决定；现有 Item 写操作没有显式 rollback。

### 2.3 身份认证与权限

认证链：

1. `OAuth2PasswordBearer` 从 `Authorization: Bearer` 提取 token。
2. `get_current_user()` 解码 JWT。
3. 使用 token subject 查询 User。
4. User 必须存在且 `is_active=True`。
5. `CurrentUser` 作为路由依赖。

依据：`backend/app/api/deps.py:16-49`。

权限：

- 普通 Item 用户只操作自己的 Item。
- `is_superuser=True` 的用户可读取、修改、删除所有 Item。
- 无权限时返回 403。
- 用户不存在返回 404。
- JWT 无效返回 403。

依据：`backend/app/api/routes/items.py:21-58`、`backend/app/api/routes/items.py:89-110`、`backend/app/api/deps.py:36-45`。

### 2.4 响应模型

现有公共响应直接复用 SQLModel Schema：

- Item 单项：`ItemPublic`
- Item 列表：`ItemsPublic`，结构为：

```json
{
  "data": [],
  "count": 0
}
```

Device 已有对应：

- `DevicePublic`
- `DevicesPublic`
- `DeviceCategoryPublic`
- `DeviceCategoriesPublic`

DevicePublic 只包含 `responsible_user_id`，不会直接暴露 User ORM 对象的敏感字段。

依据：`backend/app/models.py:115-124`、`backend/app/models.py:189-198`、`backend/app/models.py:352-363`。

## 3. Item CRUD 完整调用链

### 3.1 创建 Item

路由：

```text
POST /api/v1/items/
```

流程：

1. FastAPI 解析 `ItemCreate`。
2. FastAPI 解析 `SessionDep`。
3. FastAPI 解析 `CurrentUser`，校验 JWT 和 User active 状态。
4. 路由调用 `Item.model_validate(item_in, update={"owner_id": current_user.id})`。
5. `session.add(item)`。
6. `session.commit()`。
7. `session.refresh(item)`。
8. 使用 `ItemPublic` 作为 response model 序列化。

依据：`backend/app/api/routes/items.py:61-72`。

值得注意：`crud.create_item()` 已存在且逻辑几乎相同，但 Item 路由没有调用它。测试工具 `tests/utils/item.py` 调用了 CRUD 版本。这形成了两条创建路径。

依据：`backend/app/crud.py:63-68`、`backend/tests/utils/item.py:9-16`。

Device CRUD 应避免复制这一模式，创建逻辑只保留一个入口。

### 3.2 查询 Item 列表

路由：

```text
GET /api/v1/items/?skip=0&limit=100
```

流程：

1. 解析 Session 和 CurrentUser。
2. superuser 查询全部 Item。
3. 普通用户添加 `owner_id == current_user.id`。
4. 分别执行 count 查询和 data 查询。
5. 按 `created_at DESC` 排序。
6. `offset(skip).limit(limit)`。
7. 手动将 ORM Item 转为 `ItemPublic`。
8. 返回 `ItemsPublic(data, count)`。

依据：`backend/app/api/routes/items.py:13-45`。

当前不足：

- 没有 `skip >= 0` 和 `limit` 范围校验。
- 没有状态、名称等过滤参数。
- count 和数据查询分别构造，容易在复杂 join 时产生口径差异。

### 3.3 查询 Item 详情

路由：

```text
GET /api/v1/items/{id}
```

流程：

1. `session.get(Item, id)`。
2. 不存在返回 404。
3. 非 owner 且非 superuser 返回 403。
4. 返回 ORM Item，由 `ItemPublic` 序列化。

依据：`backend/app/api/routes/items.py:48-58`。

### 3.4 更新 Item

路由：

```text
PUT /api/v1/items/{id}
```

流程：

1. `session.get(Item, id)`。
2. 校验存在性和权限。
3. `item_in.model_dump(exclude_unset=True)`。
4. `item.sqlmodel_update(update_dict)`。
5. add、commit、refresh。
6. 返回 ItemPublic。

依据：`backend/app/api/routes/items.py:75-96`。

虽然使用 PUT，但实现是典型的局部更新语义。Device 如果沿用 PUT，应明确未传字段不更新；如果要严格遵守 HTTP 语义，可改用 PATCH。建议第一阶段继续使用 PUT 以匹配现有前端和 Item API。

### 3.5 删除 Item

路由：

```text
DELETE /api/v1/items/{id}
```

流程：

1. 查询 Item。
2. 404 和权限判断。
3. `session.delete(item)`。
4. commit。
5. 返回 `Message`。

依据：`backend/app/api/routes/items.py:99-113`。

### 3.6 异常处理

当前没有统一业务异常层，路由直接抛 `HTTPException`：

- 404：资源不存在。
- 403：权限不足。
- 400：User 创建重复邮箱、密码错误、Inactive User。
- 409：User 更新时邮箱冲突。
- 422：FastAPI/Pydantic 自动校验错误。

Device CRUD 建议统一使用：

- 404：路径中 Device/Category 不存在。
- 403：权限不足。
- 409：设备编号冲突、分类名称冲突、分类仍被引用。
- 422：负责人不存在/未启用、分类 ID 不存在等请求语义错误。

## 4. Item 测试组织

### 4.1 测试文件

`backend/tests/api/routes/test_items.py` 按接口行为组织：

- 创建成功。
- 详情成功。
- 详情不存在。
- 详情无权限。
- 列表。
- 更新成功。
- 更新不存在。
- 更新无权限。
- 删除成功。
- 删除不存在。
- 删除无权限。

依据：`backend/tests/api/routes/test_items.py:10-163`。

当前 Item 测试没有覆盖：

- 分页参数边界。
- 422 字段校验。
- count 的准确值。
- 排序。
- 过滤。

### 4.2 Fixtures

`backend/tests/conftest.py` 提供：

- 隔离测试数据库配置检查。
- `db` Session fixture。
- 每个测试外层事务和 savepoint。
- `override_get_db` 将 FastAPI Session 依赖重定向到测试 Session。
- `client` fixture。
- superuser 和 normal user token headers。

依据：`backend/tests/conftest.py:113-161`。

测试结束后回滚外层事务，不保留测试数据。依据：`backend/tests/conftest.py:124-127`。

### 4.3 测试辅助

- `create_random_user()` 使用 CRUD 创建 User。
- `create_random_item()` 先创建 User，再通过 `crud.create_item()` 创建 Item。
- 随机字符串和 token 获取在 `tests/utils/utils.py`。

依据：`backend/tests/utils/user.py:22-27`、`backend/tests/utils/item.py:9-16`、`backend/tests/utils/utils.py:9-26`。

### 4.4 当前限制

测试 conftest 在导入应用前配置隔离测试数据库，并可能读取测试配置和开发配置用于隔离校验。本次只做源码分析，没有运行 Pytest，因此没有读取实际配置值，也没有连接测试数据库。

依据：`backend/tests/conftest.py:15-81`。

## 5. Device CRUD 推荐架构

### 5.1 总体原则

建议保持现有结构，不新增完整 Service 框架：

```text
API route
  -> 认证/权限
  -> 解析 Schema
  -> 调用 crud
  -> 将业务异常映射为 HTTP

crud.py
  -> 查询和写操作
  -> 负责人 active 校验
  -> 分类存在性校验
  -> 设备与分类关联同步
  -> 单一事务 commit/rollback

models.py
  -> 输入/output Schema
  -> 长度、枚举、null、大写规范化

PostgreSQL
  -> FK、UNIQUE、CHECK、ON DELETE 最终兜底
```

### 5.2 为什么不立即引入 Service 包

- 当前项目只有一个 `crud.py`，没有 services 包。
- 所有模块使用 `from app import crud`。
- 将 `crud.py` 改造成包会影响现有导入。
- Device 业务复杂度高于 Item，但仍可由少量 CRUD 函数承载。

如果未来工单、巡检、维修模块增加大量跨实体流程，再考虑独立 service 层。

### 5.3 Device CRUD 建议函数

建议修改 `backend/app/crud.py`，增加以下函数：

| 函数 | 职责 |
|---|---|
| `get_device_by_id` | 按 ID 查询 Device |
| `get_device_by_code` | 规范化 code 后查询；更新时可排除自身 |
| `get_active_responsible_user` | 查询负责人的存在性和 active 状态 |
| `get_device_categories_by_ids` | 批量查询分类并核对缺失 ID |
| `list_devices` | 状态/分类/负责人/编号过滤、count、分页、分类预加载 |
| `create_device` | 创建设备和分类关联，单次事务 |
| `update_device` | 更新字段、负责人、分类集合，单次事务 |
| `delete_device` | 删除设备，由 DB 级联清理关联 |
| `list_device_categories` | 分类分页查询 |
| `get_device_category` | 分类详情查询 |
| `create_device_category` | 创建分类 |
| `update_device_category` | 更新分类 |
| `delete_device_category` | 检查关联后删除分类 |

可选辅助函数：

- `_sync_device_categories(session, device_id, category_ids)`：仅由创建/更新调用，内部不 commit。
- `_count_devices_for_category(session, category_id)`：删除分类前检查引用。

### 5.4 事务边界

Device 写操作应使用以下模式：

```text
开始业务操作
  -> 校验
  -> 修改 Device
  -> 同步 Link
  -> flush（需要时）
  -> commit
  -> refresh/重新查询
  -> 返回完整 Device
遇到 IntegrityError 或业务校验异常
  -> rollback
  -> 抛出领域异常
```

尤其不能：

1. 先提交 Device。
2. 再单独提交分类关联。
3. 分类关联失败后留下半成品 Device。

### 5.5 读取时分类预加载

`DevicePublic` 包含 `categories`。列表和详情应使用 eager load，避免每个 Device 单独查询分类：

```python
select(Device).options(selectinload(Device.categories))
```

分类过滤时需要通过 `DeviceCategoryLink` join，并对 Device 去重：

```python
select(Device)
.join(DeviceCategoryLink, DeviceCategoryLink.device_id == Device.id)
.where(DeviceCategoryLink.category_id == category_id)
.distinct()
```

count 查询也必须包含相同过滤条件，并使用 `count(distinct Device.id)`。

### 5.6 业务异常与 HTTP 映射

建议 CRUD 不直接抛 `HTTPException`，而是表达可映射的业务结果。可以：

- 在 `crud.py` 中定义少量领域异常；或
- 新增 `backend/app/errors.py` 集中定义异常。

推荐最小集合：

```text
DeviceCodeConflict
ResponsibleUserUnavailable
DeviceCategoriesNotFound
DeviceCategoryInUse
```

路由映射：

| 领域异常 | HTTP |
|---|---|
| `DeviceCodeConflict` | 409 |
| `ResponsibleUserUnavailable` | 422 |
| `DeviceCategoriesNotFound` | 422 |
| `DeviceCategoryInUse` | 409 |

路径资源不存在仍由路由直接返回 404。

## 6. 业务规则与代码层次对应关系

| 业务规则 | Schema 层 | CRUD/事务层 | 路由/HTTP 层 | 数据库层 |
|---|---|---|---|---|
| `device_code.strip().upper()` | 已实现，负责请求输入归一化 | 按 code 查询、预检查时再次规范化 | 查询参数进入 CRUD 前也使用同一函数 | `CHECK` 保证大写，不做应用级转换 |
| 设备编号唯一 | 字段唯一元数据 | 创建/更新前查询；捕获 IntegrityError | 返回 409 | UNIQUE index 最终兜底 |
| 负责人存在且 active | 只能校验 UUID 格式和 null | 查询 User 并检查 `is_active` | 不合理时返回 422 | FK 只保证 User 存在 |
| 一设备多分类 | `category_ids` 输入、去重 | 校验分类存在、同步 Link | 返回 categories 摘要 | 联合主键防重复 |
| `category_ids=[]` 清空 | `model_fields_set` 可区分传空与未传 | 见字段存在时 delete 全部 Link | 不自行解释空数组 | CASCADE/RESTRICT 保护 |
| 删除 Device 清理 Link | 不适用 | ORM 删除 Device | 管理员权限 | Link.device_id FK CASCADE |
| 删除被引用 Category 返回 409 | 不适用 | 删除前 count Link；捕获 IntegrityError | 映射为 409 | Link.category_id FK RESTRICT 最终兜底 |

### 6.1 编号规范化

现有实现：

- `normalize_device_code()` 在 `backend/app/models.py:15-16`。
- DeviceCreate/DeviceBase 的 before validator 在 `backend/app/models.py:239-244`。
- DeviceUpdate 的 before validator 在 `backend/app/models.py:327-332`。

CRUD 必须：

- 按 code 查询前调用 `normalize_device_code()`。
- 唯一性预检查使用规范化后的值。
- 更新时查询重复 code 排除当前设备。

不能只依赖数据库 UNIQUE，因为用户期望冲突在应用层映射为 409。

### 6.2 负责人 active 校验

已在模型中确认：

- `responsible_user_id` nullable。
- DB FK 为 `SET NULL`。
- `DeviceUpdate(responsible_user_id=None)` 可表达解除负责人。

需要在 CRUD 中：

```text
if responsible_user_id is not None:
    user = session.get(User, responsible_user_id)
    if user is None or not user.is_active:
        raise ResponsibleUserUnavailable
```

不能在 Pydantic Schema 中完成，因为 Schema 没有数据库 Session。

### 6.3 分类关联

创建：

- 校验所有 category_id 存在。
- 创建 Device。
- 创建对应 Link。
- 一个 commit。

更新：

- 未传 `category_ids`：不修改现有分类。
- `category_ids=[]`：清空 Link。
- 非空数组：替换为新的分类集合。

`DeviceUpdate()` 与 `DeviceUpdate(category_ids=[])` 的 `model_fields_set` 不同，这已通过内存静态检查确认。

### 6.4 删除

Device：

- API 仅 admin/superuser。
- ORM `session.delete(device)`。
- DB CASCADE 清理 Link。
- 不手工级联删除 Category。

Category：

- 删除前查询 `DeviceCategoryLink`。
- 有引用时 409。
- 删除时仍可能发生并发新增关联，因此必须捕获 FK `IntegrityError` 并返回 409。
- 不依赖预先删除 Link；使用 `passive_deletes="all"` 和 DB RESTRICT。

## 7. 推荐 API 接口清单

### 7.1 Device

#### GET `/api/v1/devices/`

用途：设备分页列表。

建议参数：

| 参数 | 类型 | 必填 | 说明 |
|---|---|---:|---|
| `skip` | int | 否 | 默认 0，建议 `ge=0` |
| `limit` | int | 否 | 默认 100，建议 `ge=1, le=100` |
| `status` | `DeviceStatus` | 否 | 状态过滤 |
| `category_id` | UUID | 否 | 按分类过滤 |
| `responsible_user_id` | UUID | 否 | 按负责人过滤 |
| `device_code` | str | 否 | 精确过滤，服务端规范化后查询 |

响应：`DevicesPublic`

推荐权限：所有已认证且启用的用户可读。

#### GET `/api/v1/devices/{device_id}`

响应：`DevicePublic`

行为：

- 不存在返回 404。
- 返回分类摘要。

推荐权限：所有已认证且启用的用户可读。

#### POST `/api/v1/devices/`

请求：`DeviceCreate`

响应：`DevicePublic`

行为：

- 编号自动规范化。
- 校验负责人 active。
- 校验全部分类存在。
- 创建设备和关联。

推荐权限：admin/superuser 写入。

#### PUT `/api/v1/devices/{device_id}`

请求：`DeviceUpdate`

响应：`DevicePublic`

行为：

- 未传字段不修改。
- `responsible_user_id=None` 解除负责人。
- `category_ids=[]` 清空分类。
- 传入非空 `category_ids` 时整体替换分类集合。

推荐权限：admin/superuser。

#### DELETE `/api/v1/devices/{device_id}`

响应：

```json
{
  "message": "Device deleted successfully"
}
```

行为：

- 仅 admin/superuser。
- 物理删除。
- Link 由数据库 CASCADE 清理。

### 7.2 DeviceCategory

#### GET `/api/v1/device-categories/`

参数：

- `skip`
- `limit`
- 可选 `name` 精确或包含过滤

响应：`DeviceCategoriesPublic`

推荐权限：所有已认证用户可读。

#### GET `/api/v1/device-categories/{category_id}`

响应：`DeviceCategoryPublic`

#### POST `/api/v1/device-categories/`

请求：`DeviceCategoryCreate`

响应：`DeviceCategoryPublic`

推荐权限：admin/superuser。

#### PUT `/api/v1/device-categories/{category_id}`

请求：`DeviceCategoryUpdate`

响应：`DeviceCategoryPublic`

推荐权限：admin/superuser。

#### DELETE `/api/v1/device-categories/{category_id}`

成功响应：

```json
{
  "message": "Device category deleted successfully"
}
```

被引用时：

- HTTP 409
- 建议 detail：`Device category is still referenced by devices`

推荐权限：admin/superuser。

### 7.3 是否增加专用分类绑定接口

第一阶段建议只通过 DeviceCreate/DeviceUpdate 的 `category_ids` 管理关联，理由：

- Schema 已设计。
- 一次请求可原子更新设备和分类集合。
- API 数量更少。

如果前端需要单独“添加分类/移除分类”操作，再增加：

```text
POST   /api/v1/devices/{device_id}/categories/{category_id}
DELETE /api/v1/devices/{device_id}/categories/{category_id}
```

两个接口应设计为幂等，并且只允许 admin/superuser。

## 8. 建议新增和修改的文件

### 8.1 必须修改

| 文件 | 修改内容 |
|---|---|
| `backend/app/crud.py` | 增加 Device/DeviceCategory 查询、写操作、负责人校验、分类同步和异常 |
| `backend/app/api/main.py` | 导入并注册 `devices`、`device_categories` 路由 |

### 8.2 建议新增

| 文件 | 内容 |
|---|---|
| `backend/app/api/routes/devices.py` | Device CRUD 路由 |
| `backend/app/api/routes/device_categories.py` | Category CRUD 路由 |
| `backend/tests/crud/test_device.py` | CRUD 和事务行为测试 |
| `backend/tests/api/routes/test_devices.py` | Device API 测试 |
| `backend/tests/api/routes/test_device_categories.py` | Category API 测试 |
| `backend/tests/utils/device.py` | 随机 Device/Category/Link 测试工具 |
| `backend/tests/utils/device_category.py` | 分类测试工具，可合并到 device.py |

### 8.3 条件新增

| 文件 | 条件 |
|---|---|
| `backend/app/errors.py` | 如果希望集中定义 DeviceCodeConflict、CategoryInUse 等领域异常 |

### 8.4 暂不需要修改

- `backend/app/models.py`：现有 Device/Category/Schema 已覆盖本阶段 CRUD 所需结构。
- 数据库迁移：CRUD 阶段不应再修改表结构，除非发现新的已确认需求。
- `backend/app/api/deps.py`：现有 Session/认证依赖足够。
- Docker、Compose、CI：不涉及本次功能。

## 9. 测试用例清单

### 9.1 Device Schema/CRUD 单元测试

- 编号 `eq-001`、` Eq-001 `、`EQ-001` 均保存为 `EQ-001`。
- 空白设备和分类名称被拒绝。
- Device 默认状态为 `idle`。
- 非法状态被拒绝。
- `DeviceUpdate()` 不修改字段。
- `DeviceUpdate(responsible_user_id=None)` 可解除负责人。
- `DeviceUpdate(category_ids=[])` 可识别为清空分类。
- `category_ids` 重复值被去重。

### 9.2 Device API 测试

创建：

- 最小字段创建成功，状态 idle。
- 小写编号保存为大写。
- 带 active 负责人创建成功。
- 带多个分类创建成功。
- 不存在负责人返回 422。
- inactive 负责人返回 422。
- 不存在分类 ID 返回 422，且不留下半成品 Device。
- 重复编号的不同大小写形式返回 409。
- 纯空白编号/名称返回 422。

查询：

- 列表默认分页。
- `skip/limit` 边界。
- `count` 正确。
- 状态过滤。
- 分类过滤不产生重复 Device。
- 负责人过滤。
- 小写 `device_code` 查询命中大写存储值。
- 详情返回 categories。
- 详情不存在 404。

更新：

- 普通字段更新。
- 编号更新自动大写。
- 更新为自身相同编号不冲突。
- 更新为其他设备编号返回 409。
- 负责人改为 active User。
- 负责人传 null 清空。
- 负责人改为 inactive User 返回 422。
- 未传 `category_ids` 不清空分类。
- `category_ids=[]` 清空分类。
- 非空 `category_ids` 替换分类集合。
- 分类 ID 无效时不发生部分更新。

删除：

- superuser 删除成功。
- normal user 删除返回 403。
- 删除不存在返回 404。
- 删除后 Link 不再存在。
- Device 删除不删除 Category。

### 9.3 DeviceCategory API 测试

- 创建成功。
- 名称首尾空格被清理。
- 重名返回 409。
- 列表和分页。
- 详情 404。
- 更新成功。
- 未使用分类删除成功。
- 被引用分类删除返回 409。
- 分类删除失败后 Link 和设备仍存在。
- normal user 写操作返回 403。

### 9.4 关系与数据库约束测试

- 删除 active 负责人 User 后 Device 保留，`responsible_user_id` 变为 null。
- 删除 Device 后 Link 自动删除。
- 删除 Category 被 RESTRICT 阻止。
- 同一 Device/Category 联合主键阻止重复 Link。
- DeviceCode 唯一索引阻止并发重复。
- 状态 CHECK、大写 CHECK、非空白 CHECK。

## 10. 潜在风险

### 10.1 高优先级风险

| 风险 | 说明 | 建议 |
|---|---|---|
| 多表写入非原子 | Device 与 Link 分两次 commit 可能留下半成品 | `create_device`/`update_device` 内部只 commit 一次，异常 rollback |
| 负责人校验只做应用层 | FK 不保证 `is_active=True` | CRUD 必须查询 active User；并在同一事务内完成 |
| 唯一性并发竞争 | 预查询后仍可能被并发请求抢先插入 | 统一捕获 IntegrityError 并映射 409 |
| 分类删除竞态 | 预检查后可能出现新 Link | 捕获 FK RESTRICT 的 IntegrityError 并返回 409 |

### 10.2 中优先级风险

| 风险 | 说明 | 建议 |
|---|---|---|
| N+1 查询 | DevicePublic 包含 categories | 使用 `selectinload(Device.categories)` |
| 分类过滤 count 重复 | JOIN Link 会使同一 Device 出现多次 | count distinct 和 select distinct |
| 错误使用 PUT/PATCH | 当前 Item 使用 PUT 但为局部更新 | 明确 Device 语义，推荐第一阶段沿用 PUT |
| 业务异常泄漏 SQLAlchemy 细节 | IntegrityError 直接返回会成为 500 | CRUD/route 映射为 409 |
| 权限规则未确认 | 目前只知道删除必须 admin | 写操作默认建议 admin，需业务确认 |

### 10.3 低优先级风险

- 列表过滤参数缺少索引时可能变慢，尤其是 name 包含查询。
- Category 名称当前为普通唯一索引，大小写不同可能被视为不同名称。
- 负责人和分类 response 只有 ID/摘要，前端可能需要额外名称字段。
- 若未来直接 SQL 写入，timestamp 和 updated_at 不会自动由 ORM 维护。

## 11. 需要确认的问题

1. Device 的创建和更新是否也仅允许 admin/superuser？当前只确认了删除必须管理员。
2. Device 列表和详情是否所有 active 用户都可读，还是按负责人/部门限制？
3. `PUT /devices/{id}` 是否保持 Item 风格的局部更新，还是改为 PATCH 语义？
4. 更新时非空 `category_ids` 是否确认采用“整体替换”语义？
5. 不存在负责人返回 422，inactive 负责人也返回 422，是否符合前端约定？
6. 不存在分类 ID 返回 422，还是希望返回 404？
7. 分类名称是否要求不区分大小写唯一？
8. Device 列表是否需要名称模糊搜索，还是只需编号、状态、分类和负责人过滤？
9. DevicePublic 是否需要返回负责人姓名等非敏感摘要？当前只有 `responsible_user_id`。
10. 状态变化是否需要限制合法转换矩阵？当前 Schema 只限制状态枚举值。
11. 分类被引用时只返回 409，还是需要返回引用设备数量？
12. 是否需要专用分类绑定/解绑接口，还是只使用 `category_ids` 更新？

## 12. 推荐实施顺序

1. 确认权限和异常状态码。
2. 在 `crud.py` 增加查询/校验/事务函数和测试辅助所需接口。
3. 实现 Device 路由。
4. 实现 DeviceCategory 路由。
5. 注册路由。
6. 增加测试工具和 CRUD/API 测试。
7. 运行 Ruff、类型检查和隔离数据库测试。
8. 后端 API 稳定后重新生成 OpenAPI 客户端。

本次只完成架构分析与方案设计，没有实现 CRUD。
