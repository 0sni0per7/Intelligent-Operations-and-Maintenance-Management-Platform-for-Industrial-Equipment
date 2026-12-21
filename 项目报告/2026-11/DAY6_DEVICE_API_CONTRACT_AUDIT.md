# Day 6 Phase 3B-2：设备管理 API 契约与边界行为复核

> 审计日期：2026-11-13
>
> 性质：只读 API、Schema、OpenAPI 和测试审查。
>
> 本次没有修改代码、测试、Schema 或配置，没有生成前端 Client，没有连接数据库，没有执行 Git 操作。

## 1. 审计结论

后端运行时 API 行为整体正确，10 个接口均已注册并具有认证 security requirement。

但当前 OpenAPI 契约尚不适合直接生成前端 API Client：

- Update Schema 将部分运行时会拒绝的 `null` 暴露为合法请求。
- 401、403、404、409 没有声明在 OpenAPI responses 中。
- 业务 422 与 FastAPI 自动校验 422 的实际响应结构不同，但 OpenAPI 只声明了校验错误结构。
- `DevicePublic.status` 在响应中始终存在，但 OpenAPI 将其标为可选。

未发现后端 API 的 Critical/High 运行时阻断问题，但存在 **Medium 级契约不一致**。

**建议：先修复 API OpenAPI 契约，再生成前端 Client。**

## 2. OpenAPI 接口完整性

### 2.1 检查方法

本次使用与 `app.main` 相同的 `api_router` 和 operation ID 规则，在内存中调用 `app.openapi()`。

没有写 OpenAPI 文件，没有连接数据库。

### 2.2 Device 接口

| 方法 | 路径 | Operation ID | 请求 | 成功响应 |
|---|---|---|---|---|
| GET | `/api/v1/devices/` | `devices-read_devices` | Query | `DevicesPublic` |
| GET | `/api/v1/devices/{device_id}` | `devices-read_device` | UUID path | `DevicePublic` |
| POST | `/api/v1/devices/` | `devices-create_device` | `DeviceCreate` | `DevicePublic` |
| PUT | `/api/v1/devices/{device_id}` | `devices-update_device` | UUID path + `DeviceUpdate` | `DevicePublic` |
| DELETE | `/api/v1/devices/{device_id}` | `devices-delete_device` | UUID path | `Message` |

结论：5 个接口、HTTP 方法、路径和 operation ID 均存在且唯一。

### 2.3 DeviceCategory 接口

| 方法 | 路径 | Operation ID | 请求 | 成功响应 |
|---|---|---|---|---|
| GET | `/api/v1/device-categories/` | `device-categories-read_device_categories` | Query | `DeviceCategoriesPublic` |
| GET | `/api/v1/device-categories/{category_id}` | `device-categories-read_device_category` | UUID path | `DeviceCategoryPublic` |
| POST | `/api/v1/device-categories/` | `device-categories-create_device_category` | `DeviceCategoryCreate` | `DeviceCategoryPublic` |
| PUT | `/api/v1/device-categories/{category_id}` | `device-categories-update_device_category` | UUID path + `DeviceCategoryUpdate` | `DeviceCategoryPublic` |
| DELETE | `/api/v1/device-categories/{category_id}` | `device-categories-delete_device_category` | UUID path | `Message` |

结论：5 个接口、HTTP 方法、路径和 operation ID 均存在且唯一。

### 2.4 操作 ID 命名

Operation ID 由项目现有函数生成：

```text
{route.tags[0]}-{route.name}
```

依据：`backend/app/main.py:14-15`。

当前 ID 使用 `tag + 下划线函数名`，与现有项目生成策略一致。它不影响 OpenAPI 唯一性；前端生成器会按现有规则转换方法名。

## 3. OpenAPI 参数检查

### 3.1 Device 列表参数

实际 OpenAPI：

| 参数 | Schema | 结论 |
|---|---|---|
| `skip` | integer，minimum 0，default 0 | 正确 |
| `limit` | integer，minimum 1，maximum 100，default 100 | 正确 |
| `status` | `DeviceStatus \| null` | 正确 |
| `category_id` | UUID \| null | 正确 |
| `responsible_user_id` | UUID \| null | 正确 |
| `device_code` | string \| null | 基本正确 |

低风险问题：

- `device_code` 查询参数没有声明 `maxLength=64`，而创建字段有该限制。
- 这不会造成数据库写入问题，但 OpenAPI 不能帮助 Client 在发送前阻止超长查询字符串。

### 3.2 Device Category 列表参数

| 参数 | Schema | 结论 |
|---|---|---|
| `skip` | integer，minimum 0，default 0 | 正确 |
| `limit` | integer，minimum 1，maximum 100，default 100 | 正确 |

没有名称搜索参数，符合已确认业务规则。

### 3.3 路径参数

device_id、category_id 均为：

```text
type: string
format: uuid
required: true
```

结论正确。

## 4. 权限边界复核

### 4.1 OpenAPI security

全部 10 个操作都包含：

```json
[{"OAuth2PasswordBearer": []}]
```

因此 OpenAPI 可以识别所有接口需要 bearer token。

### 4.2 运行时读取权限

Device/Category 读取路由使用 `_current_user: CurrentUser`：

- `backend/app/api/routes/devices.py:27-59`
- `backend/app/api/routes/device_categories.py:26-52`

`CurrentUser` 依赖实际为 `get_current_user`，并检查：

- JWT；
- User 存在；
- `is_active=True`。

依据：`backend/app/api/deps.py:30-49`。

结论：读取接口没有遗漏认证依赖。

### 4.3 运行时写入权限

所有写入路由都使用：

```python
dependencies=[Depends(get_current_active_superuser)]
```

位置：

- Device POST/PUT/DELETE：`backend/app/api/routes/devices.py:62-114`
- Category POST/PUT/DELETE：`backend/app/api/routes/device_categories.py:55-110`

管理员依赖实际检查 `current_user.is_superuser`。依据：`backend/app/api/deps.py:52-56`。

结论：普通 active 用户无法执行写操作。

### 4.4 OpenAPI 对管理员权限的表达

OpenAPI 只能表达 bearer authentication，不能标准表达“is_superuser=True”。

因此生成 Client 只能知道接口需要登录，不能从类型系统知道写接口需要管理员角色。这是 OpenAPI 的能力边界，不是后端权限遗漏。

### 4.5 权限绕过检查

在 `backend/app/api` 中搜索 Device/DeviceCategory 路由，只找到：

- `devices.py`
- `device_categories.py`
- 共享异常映射文件

没有发现其他 API 路径可以创建、更新或删除 Device/Category。

结论：未发现其他 API 路径绕过管理员权限。

## 5. 请求与响应 Schema 检查

### 5.1 DeviceCreate

OpenAPI 结果：

- `device_code`：string，1-64，必填；
- `name`：string，1-255，必填；
- optional 文本和日期；
- `status`：`DeviceStatus`，default `idle`；
- `responsible_user_id`：UUID 或 null；
- `category_ids`：UUID array，非必填。

结论：

- 负责人允许为空；
- 创建时可不传分类；
- status 默认值正确；
- UUID/date/enum 类型正确。

### 5.2 DeviceUpdate

OpenAPI 结果：

- 所有字段非必填；
- `responsible_user_id` 允许 null；
- `category_ids` 为 UUID array；
- `device_code`、`name`、`status` 当前显示为 nullable。

行为：

- 未传字段由 `exclude_unset=True` 保留；
- 显式 `responsible_user_id=null` 允许解除负责人；
- `category_ids=[]` 清空分类；
- 非空 `category_ids` 替换分类；
- `device_code`、`name`、`status` 显式 null 会被模型 validator 拒绝。

### 5.3 DevicePublic

包含：

- 设备业务字段；
- `responsible_user_id`；
- categories；
- created/updated。

不包含：

- email；
- hashed_password；
- is_superuser；
- 其他 User 敏感字段。

结论：没有泄露不必要的用户信息。

### 5.4 DeviceCategoryCreate / Update

Create：

- name 必填，1-255；
- description 可空。

Update：

- name 和 description 非必填；
- 实际运行时显式 `name=null` 会被 validator 拒绝；
- OpenAPI 当前却把 name 显示为 nullable。

### 5.5 DeviceCategoryPublic

包含 id、name、description、created_at、updated_at。

不包含 devices 反向集合，没有反向关系泄露。

### 5.6 分页响应

`DevicesPublic` 和 `DeviceCategoriesPublic` 都是：

```json
{
  "data": [],
  "count": 0
}
```

与现有 Item/User 列表 `{data, count}` 约定一致。

## 6. 发现的问题

### 6.1 Medium：Update Schema 的 nullable 契约与运行时不一致

OpenAPI 当前声明以下字段允许 null：

- `DeviceUpdate.device_code`
- `DeviceUpdate.name`
- `DeviceUpdate.status`
- `DeviceCategoryUpdate.name`

但运行时模型 validator 会拒绝这些 null：

- `backend/app/models.py:346-349`
- `backend/app/models.py:216-219`

影响：

- 生成的前端类型会允许传 null。
- 前端可能基于错误类型构造请求，最终收到 422。
- 契约与运行时行为不一致。

风险等级：**Medium**

是否需要修复：**建议在 Client 生成前修复。**

推荐方案：

- 保持运行时拒绝 null。
- 为 Update Schema 提供非 nullable 的 OpenAPI JSON Schema。
- 可以使用 Pydantic JSON Schema override 或专用 API schema，不要放宽业务校验。

建议测试：

- 显式 null 请求返回 422。
- OpenAPI 中对应 Update 字段不包含 null。

### 6.2 Medium：OpenAPI 未声明业务错误响应

实际 OpenAPI 对 Device/Category 操作只声明：

- 200 成功响应；
- 422 FastAPI 自动校验响应。

未声明：

- 401；
- 403；
- 404；
- 409；
- 业务规则产生的 422。

影响：

- 生成 Client 不会获得完整的错误响应类型。
- 前端只能使用通用错误处理。
- 409/404 等状态码无法从 OpenAPI 类型中发现。

风险等级：**Medium**

是否需要修复：**建议在 Client 生成前修复。**

推荐方案：

- 在路由装饰器增加 `responses` 声明。
- 定义统一 `ErrorDetail` response schema，例如 `{detail: string}`。
- 对业务 422 明确声明其 `detail` 为 string。

### 6.3 Medium：422 响应结构存在冲突

FastAPI 自动 422 使用 `HTTPValidationError`，结构为：

```json
{
  "detail": [
    {
      "loc": [],
      "msg": "",
      "type": ""
    }
  ]
}
```

业务 422 实际由 `HTTPException(detail="...")` 返回：

```json
{
  "detail": "Responsible user does not exist or is inactive"
}
```

当前 OpenAPI 只引用 `HTTPValidationError`，不能描述业务 422 的 string detail。

风险等级：**Medium**

是否需要修复：**建议在 Client 生成前修复。**

推荐方案：

- 为业务 422 使用明确 response schema。
- 如强制保持相同 422 状态码，可使用 `oneOf/anyOf` 描述两种响应；
- 或统一业务错误响应结构后进行声明。

### 6.4 Low：DevicePublic.status 被标为可选

`DevicePublic.status` 继承默认值 `idle`，因此 OpenAPI 不把 status 放入 required，但实际响应始终包含 status。

影响：

- 生成的前端类型可能把 status 视为 optional。
- 前端需要额外处理不存在状态，产生不必要的类型分支。

风险等级：**Low**

是否需要修复：建议在 Client 生成前顺手修复。

推荐方案：

- 为响应单独声明必填 `status: DeviceStatus`，不要继承创建默认值语义。

### 6.5 Low：device_code 查询参数无 maxLength

DeviceCreate 的 device_code 最多 64，但列表查询参数只是任意 string。

影响：

- Client 类型和参数校验不完整。
- 超长值通常只是查不到数据，不会造成写入错误。

风险等级：**Low**

是否需要修复：可以推迟。

推荐方案：

- 为 Query 参数添加 `max_length=64`。

### 6.6 Low：category_ids 的省略和空数组语义未在 OpenAPI 中说明

运行时会区分：

- 字段省略：保持原分类；
- `category_ids=[]`：清空分类；
- 非空数组：替换分类。

OpenAPI 只能看出字段可选，不能表达上述状态语义。

风险等级：**Low**

是否需要修复：建议补充字段 description 或 API 文档。

## 7. 异常映射复核

实际映射：

| 场景 | 运行时状态码 | OpenAPI 声明 |
|---|---:|---|
| DeviceCodeConflict | 409 | 未声明 |
| DeviceCategoryNameConflict | 409 | 未声明 |
| DeviceCategoryInUse | 409 | 未声明 |
| ResponsibleUserUnavailable | 422 string detail | 仅声明 validation 422 |
| DeviceCategoriesNotFound | 422 string detail | 仅声明 validation 422 |
| Device 不存在 | 404 | 未声明 |
| Category 不存在 | 404 | 未声明 |

路由只捕获 `DeviceCRUDError`，未知异常不转换、不吞掉。实现正确。

问题集中在 OpenAPI 文档，不在运行时映射。

## 8. 现有测试覆盖

API 测试文件：

- `backend/tests/api/routes/test_devices.py`
- `backend/tests/api/routes/test_device_categories.py`

测试数量：27。

已覆盖：

- 匿名读取 401；
- normal user 读取 200；
- 写接口 normal user 403；
- superuser 写成功；
- 分页边界；
- Device 过滤；
- 404；
- Device code conflict；
- Category name conflict；
- Category in use；
- 负责人不可用；
- 分类不存在；
- DevicePublic categories；
- 响应 detail 文案。

建议补充：

1. OpenAPI 契约测试，确认 10 个路径和 security。
2. OpenAPI responses 包含 401/403/404/409。
3. Update Schema 不宣称非空字段 nullable。
4. DevicePublic.status required。
5. API 更新时 `device_code`、`name`、`status` 显式 null 返回 422。
6. `DeviceCategoryUpdate.name=null` 返回 422。
7. API 层验证 `category_ids` 省略、`[]`、非空三种语义。
8. API 层验证 `responsible_user_id=null` 解除负责人。
9. 无效 UUID 返回 422。
10. 分类列表分页边界 422。
11. 响应 JSON 不包含 User 敏感字段。

## 9. 是否建议进入前端 Client 生成阶段

**当前建议：暂缓。**

后端运行时行为没有阻塞性问题，但 OpenAPI 契约存在以下 Client 生成风险：

- 生成的 Update 类型会错误允许 null；
- 生成的 422 类型不能覆盖业务错误结构；
- 生成的 Client 不会知道 401/403/404/409。

建议先完成以下最小修复：

1. 修正 Update Schema 的 nullable 声明。
2. 修正 DevicePublic.status required。
3. 为业务错误增加 OpenAPI responses 和统一 ErrorDetail schema。
4. 更新 422 声明以兼容校验错误和业务错误。
5. 增加 OpenAPI contract tests。

完成后重新生成 OpenAPI 检查，再执行前端 Client 生成。

## 10. 本次执行情况

- 读取了当前路由、Schema、认证依赖和测试。
- 在内存中生成并检查 OpenAPI，不写文件。
- 没有运行数据库测试。
- 没有连接开发数据库。
- 没有修改任何代码或配置。
- 没有生成前端 Client。
- 没有执行 Git 操作。
