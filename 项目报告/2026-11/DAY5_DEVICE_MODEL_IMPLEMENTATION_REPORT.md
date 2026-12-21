# Day 5：设备管理模块第一阶段数据模型实施报告

> 实施日期：2026-11-12
>
> 实施范围：Device、DeviceCategory、DeviceCategoryLink、User 负责人关系、Pydantic/SQLModel Schema、Alembic 迁移草案。
>
> 当前状态：源代码和迁移草案已完成，静态检查通过；未连接数据库，未执行迁移，未执行路由/CRUD/数据库运行时测试。

## 1. 修改和新增的文件

| 状态 | 文件 | 说明 |
|---|---|---|
| 修改 | `backend/app/models.py` | 增加设备领域模型、状态枚举、编号规范化、Schema、约束和 User 关系 |
| 新增 | `backend/app/alembic/versions/b7d4e9f2a1c3_add_device_management_models.py` | 设备管理三张新表的 Alembic 迁移草案 |
| 新增 | `DAY5_DEVICE_MODEL_IMPLEMENTATION_REPORT.md` | 本实施报告 |

没有修改以下内容：

- `backend/app/crud.py`
- `backend/app/api/routes/`
- `backend/app/core/`
- 现有 User/Item 的业务接口和删除逻辑
- Docker Compose
- CI Workflow
- 测试数据库配置

工作区中已有的 `.vscode/launch.json`、`.idea/`、Day 3/Day 4 报告等用户改动均未覆盖或清理。

## 2. 模型及字段实现情况

### 2.1 DeviceStatus

实现了 `DeviceStatus(StrEnum)`，包含：

| 值 | 含义 |
|---|---|
| `in_service` | 运行中 |
| `idle` | 闲置，默认状态 |
| `maintenance` | 维修中 |
| `out_of_service` | 停机 |
| `retired` | 已退役 |
| `scrapped` | 已报废 |

实现位置：`backend/app/models.py:127-133`。

### 2.2 Device

表名：`device`。

| 字段 | 实现 | 数据库约束/说明 |
|---|---|---|
| `id` | `UUID`，`uuid.uuid4` | 主键 |
| `device_code` | `VARCHAR(64)` | 非空、唯一索引、大写规范化、非纯空白 CHECK |
| `name` | `VARCHAR(255)` | 非空、非纯空白 CHECK、首尾空格清理 |
| `model` | `VARCHAR(128)`，可空 | 无额外约束 |
| `manufacturer` | `VARCHAR(255)`，可空 | 无额外约束 |
| `location` | `VARCHAR(255)`，可空 | 无额外约束 |
| `purchase_date` | `DATE`，可空 | 无额外约束 |
| `commissioned_at` | `DATE`，可空 | 明确使用 DATE |
| `status` | `VARCHAR(20)`，默认 `idle` | Pydantic 默认值、数据库默认值、CHECK 约束、索引 |
| `responsible_user_id` | `UUID`，可空 | 外键 `user.id`，`ON DELETE SET NULL`，索引 |
| `notes` | `VARCHAR(2000)`，可空 | 无额外约束 |
| `created_at` | `TIMESTAMPTZ` | 非空，Python UTC 默认值 |
| `updated_at` | `TIMESTAMPTZ` | 非空，Python UTC 默认值和 ORM `onupdate` |

实现位置：`backend/app/models.py:223-300`。

`category_ids` 只存在于输入 Schema，不是 `device` 表列。已通过 metadata 检查确认。

### 2.3 DeviceCategory

表名：`device_category`。

| 字段 | 实现 | 数据库约束/说明 |
|---|---|---|
| `id` | `UUID`，`uuid.uuid4` | 主键 |
| `name` | `VARCHAR(255)` | 非空、唯一索引、非纯空白 CHECK、首尾空格清理 |
| `description` | `VARCHAR(255)`，可空 | 无额外约束 |
| `created_at` | `TIMESTAMPTZ` | 非空 |
| `updated_at` | `TIMESTAMPTZ` | 非空，ORM `onupdate` |

实现位置：`backend/app/models.py:137-186`。

### 2.4 DeviceCategoryLink

表名：`device_category_link`。

| 字段 | 实现 | 约束 |
|---|---|---|
| `device_id` | `UUID` | 联合主键、外键 `device.id`、`ON DELETE CASCADE` |
| `category_id` | `UUID` | 联合主键、外键 `device_category.id`、`ON DELETE RESTRICT`、普通索引 |

联合主键为 `(device_id, category_id)`，因此数据库层天然阻止重复关联。

实现位置：`backend/app/models.py:149-162`。

### 2.5 User 负责人关系

在现有 User 上增加了：

```python
responsible_devices: list[Device] = Relationship(
    back_populates="responsible_user",
    passive_deletes=True,
)
```

实现位置：`backend/app/models.py:71-74`。

该关系没有 `cascade_delete=True`，metadata 检查确认其 ORM cascade 集合不包含 `delete`。删除 User 时由数据库外键 `ON DELETE SET NULL` 保留 Device 并清空负责人。

## 3. 设备编号大写规范化

### 3.1 可复用规范化函数

实现位置：`backend/app/models.py:15-16`。

```python
def normalize_device_code(value: str) -> str:
    return value.strip().upper()
```

这个函数是后续 CRUD 创建、更新和查询应共同调用的规范化入口。当前阶段没有新增设备查询 API，因此“查询时调用同一函数”已预留实现位置，但还没有查询路由可以接入。

### 3.2 创建和模型输入

`DeviceBase` 使用 Pydantic `field_validator(mode="before")` 调用规范化函数，位置：`backend/app/models.py:239-244`。

- `eq-001` 转为 `EQ-001`
- `Eq-001` 转为 `EQ-001`
- ` EQ-001 ` 转为 `EQ-001`
- 纯空白转为空字符串后，由 `min_length=1` 拒绝

DeviceCreate、Device 表模型的输入都继承此验证。

### 3.3 更新输入

`DeviceUpdate` 独立实现同一验证逻辑，位置：`backend/app/models.py:327-332`。

更新时显式传入 `device_code` 也会先规范化，再执行长度和唯一性检查。

### 3.4 数据库兜底约束

数据库增加：

```sql
CHECK (device_code = upper(btrim(device_code)))
```

位置：`backend/app/models.py:269-272` 和迁移草案第 72-75 行。

应用层仍是唯一规范化入口，数据库 CHECK 用于阻止绕过 ORM 的小写写入。

## 4. 外键、删除策略和索引

| 对象 | 实现 |
|---|---|
| `device.responsible_user_id -> user.id` | `ON DELETE SET NULL` |
| `device_category_link.device_id -> device.id` | `ON DELETE CASCADE` |
| `device_category_link.category_id -> device_category.id` | `ON DELETE RESTRICT` |
| User -> Device ORM 关系 | 无删除级联，`passive_deletes=True` |
| 多对多 ORM 删除行为 | `passive_deletes="all"`，由数据库外键决定 |

索引：

| 索引 | 唯一 | 用途 |
|---|---:|---|
| `ix_device_device_code` | 是 | 规范化编号唯一性 |
| `ix_device_responsible_user_id` | 否 | 负责人关联查询 |
| `ix_device_status` | 否 | 状态筛选 |
| `ix_device_category_name` | 是 | 分类名称唯一性 |
| `ix_device_category_link_category_id` | 否 | 按分类反向查询设备和 RESTRICT 检查 |

联合主键 `(device_id, category_id)` 的索引支持按设备查询分类。

## 5. Schema 校验规则

### 5.1 已实现 Schema

- `DeviceBase`
- `DeviceCreate`
- `DeviceUpdate`
- `DevicePublic`
- `DevicesPublic`
- `DeviceCategoryBase`
- `DeviceCategoryCreate`
- `DeviceCategoryUpdate`
- `DeviceCategoryPublic`
- `DeviceCategoriesPublic`

### 5.2 DeviceCreate

- 继承 DeviceBase 的字符串、长度、状态和编号规范化校验。
- `responsible_user_id` 可空。
- `category_ids` 默认空列表。
- `category_ids` 在 Schema 层去重并保持首次出现顺序。
- `category_ids` 不是数据库列。

### 5.3 DeviceUpdate

- 除 `responsible_user_id=None` 外，未传字段不会被强制更新。
- `responsible_user_id=None` 可通过 `model_fields_set` 和 `exclude_unset=True` 识别为解除负责人。
- `device_code`、`name`、`status` 显式传 `None` 会触发 Pydantic 校验错误。
- 未传上述字段时不报错。
- `category_ids=[]` 表示清空关联；未传 `category_ids` 时不会被 `exclude_unset=True` 输出。
- `category_ids=None` 不符合列表类型，会被拒绝。

### 5.4 DeviceCategoryUpdate

- `name` 会去除首尾空格。
- `name="   "` 被拒绝。
- 显式 `name=None` 被拒绝。

### 5.5 Public Schema

`DevicePublic` 只暴露：

- 设备业务字段；
- `responsible_user_id`；
- 分类公开摘要 `categories`；
- 时间字段。

没有暴露 User 的 `email`、`hashed_password`、`is_superuser` 等字段。

## 6. Alembic 迁移草案

文件：`backend/app/alembic/versions/b7d4e9f2a1c3_add_device_management_models.py`

Revision：`b7d4e9f2a1c3`

Down revision：`fe56fa70289e`

### 6.1 upgrade 内容

按依赖顺序创建：

1. `device_category`
2. `device`
3. `device_category_link`

包括：

- UUID 主键；
- DATE 类型购买日期和投用日期；
- `TIMESTAMPTZ` 创建和更新时间，且非空；
- Device 状态默认 `idle`；
- 六个状态的 CHECK；
- 设备编号、设备名称、分类名称非空白 CHECK；
- 设备编号大写规范化 CHECK；
- 负责人 `SET NULL` 外键；
- 关联表联合主键；
- 关联表 `CASCADE` 和 `RESTRICT` 外键；
- 设计要求的唯一索引和普通索引。

### 6.2 downgrade 内容

按相反顺序删除：

1. `device_category_link`
2. `device`
3. `device_category`

同时删除新增索引。

### 6.3 静态审查结果

- revision 链无重复，结果为 `fe56fa70289e -> b7d4e9f2a1c3`。
- 新 revision 没有子 revision，是当前草案 head。
- upgrade 建表顺序和 downgrade 删表顺序正确。
- 外键动作、联合主键、CHECK 和索引与 SQLModel metadata 名称一致。
- 迁移文件可以被 Python 解析、编译和静态导入。
- 未调用 `SQLModel.metadata.create_all()`。
- 没有执行 `alembic upgrade`、`alembic downgrade` 或任何数据库 DDL。

## 7. 静态检查结果

| 检查 | 命令 | 结果 |
|---|---|---|
| Python 模型导入 | 导入 `app.models` 中的设备模型和 Schema | 通过 |
| 模型契约探针 | 编号规范化、默认状态、显式 null、空字符串 | 通过 |
| Ruff lint | `ruff check --config backend/pyproject.toml backend/app/models.py` | `All checks passed!` |
| Ruff format | `ruff format --check --config backend/pyproject.toml backend/app/models.py` | 已格式化 |
| migration Ruff lint | `ruff check --isolated --select E,F,I,W,B ...` | `All checks passed!` |
| migration Ruff format | `ruff format --check --isolated ...` | 已格式化 |
| migration 语法/静态导入 | `compile()` + `importlib` | 通过 |
| revision 链和操作顺序 | AST 静态审查 | 通过 |
| SQLModel metadata | 检查列、PK、FK、CHECK、索引、关系和 nullability | 通过 |
| `git diff --check` | `git diff --check` | 无输出，exit code 0 |
| 新增文件尾随空白 | PowerShell 正则检查 | 未发现 |

metadata 验证明确确认：

- `device_category_link` 联合主键为 `device_id, category_id`；
- 负责人外键为 `SET NULL`；
- 设备外键为 `CASCADE`；
- 分类外键为 `RESTRICT`；
- 新表时间字段非空；
- `commissioned_at` 为 DATE；
- `status` 为 `VARCHAR(20)` 且默认 `idle`；
- `category_ids` 不在 `device` 表中；
- User 关系没有 ORM delete cascade。

## 8. 尚未解决的问题

1. **负责人必须是存在且 `is_active=True` 的用户**
   - 数据库外键只能保证 User 存在，不能直接比较 `user.is_active`。
   - 当前阶段没有设备 CRUD/API，因此该规则需要在下一阶段的创建、更新和分配负责人逻辑中通过数据库会话校验。
   - 不能只用 Pydantic 静态 Schema 检查 `is_active`。

2. **查询路径的编号规范化**
   - `normalize_device_code()` 已可复用。
   - 当前没有设备查询 API，后续所有按编号查询、冲突检查和唯一性预检查都必须调用该函数。

3. **category_ids 持久化**
   - 创建和更新 Schema 已提供 `category_ids`。
   - 向 `device_category_link` 写入或同步关联需要下一阶段 CRUD/Service 实现。

4. **classification name 大小写唯一性**
   - 当前分类名称在去空格后使用普通唯一索引。
   - 已确认规则没有要求分类名称不区分大小写；如业务要求，需要另建表达式唯一索引迁移。

## 9. 明确未执行的运行时测试和数据库操作

以下内容没有执行：

- 没有连接任何数据库。
- 没有执行 `alembic upgrade`。
- 没有执行 `alembic downgrade`。
- 没有在真实 PostgreSQL 上创建表、索引、CHECK 或外键。
- 没有执行数据库写入、事务或回滚测试。
- 没有执行 pytest 全量测试。
- 没有执行设备 CRUD/API 测试。
- 没有测试删除 User 时真实数据库的 SET NULL 效果。
- 没有测试删除 Device 时真实数据库的 CASCADE 效果。
- 没有测试删除被引用 Category 时真实数据库的 RESTRICT 效果。
- 没有测试唯一索引在并发写入下的行为。
- 没有执行 Docker、CI 或测试数据库配置。
- 没有执行 Git add、commit、push、reset 或 clean。

本次通过的是 Python 模型/Schema 契约、SQLModel metadata 和迁移文件静态检查，不等同于数据库集成测试通过。
