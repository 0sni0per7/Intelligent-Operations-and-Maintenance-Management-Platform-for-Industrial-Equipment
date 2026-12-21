# Day 5：设备管理模块数据模型设计

> 状态：设计建议，尚未实现。
>
> 设计日期：2026-11-12
>
> 范围：Device、DeviceCategory、DeviceCategoryLink，以及 Device 与现有 User 的负责人关联。
>
> 边界：本报告不修改源代码、不创建或执行迁移、不连接或修改数据库。文中的 SQLAlchemy 代码仅为结构示意，不代表项目已经包含这些模型。

## 1. 现有模型规范调查

### 1.1 技术栈与数据库

| 项目 | 现有事实 | 依据 |
|---|---|---|
| ORM | SQLModel，版本范围为 `>=0.0.46,<1.0.0` | `backend/pyproject.toml:16` |
| Pydantic | Pydantic 2.x，版本范围为 `>=2.13.5` | `backend/pyproject.toml:10` |
| 迁移 | Alembic，版本范围为 `>=1.19.1,<2.0.0`，并配置 `compare_type=True` | `backend/pyproject.toml:13`、`backend/app/alembic/env.py:49-77` |
| 数据库 | PostgreSQL 18 | `compose.yml:20-32` |
| 驱动 | `postgresql+psycopg://` | `backend/app/core/config.py:31-40` |

### 1.2 模型组织方式

- 当前业务模型、数据库表和 Pydantic Schema 都集中在 `backend/app/models.py`。
- 命名遵循 `UserBase`、`UserCreate`、`UserUpdate`、`UserPublic`、`UsersPublic` 的模式。
- 数据库表由 SQLModel `table=True` 的模型表示，当前没有独立 `schemas/` 或 `models/` 包。
- 现有代码只有 User 和 Item 两个业务实体，没有设备和分类相关实现。

依据：`backend/app/models.py:13-105`。

### 1.3 主键、字符串和时间戳规范

| 规范项 | 现有实现 | 对 Day 5 的影响 |
|---|---|---|
| 主键 | UUID，`default_factory=uuid.uuid4` | Device 和 DeviceCategory 建议继续使用 UUID |
| 字符串 | Pydantic/SQLModel `max_length`，历史迁移将业务字符串统一到 `VARCHAR(255)` | 新字段应显式给 `max_length`，不能依赖数据库无限长度 |
| 必填文本 | `min_length=1`，例如 Item.title | device_code、name、category.name 应禁止空字符串 |
| 时间 | `datetime.now(UTC)`，迁移使用 `DateTime(timezone=True)` | Device 的时间字段应使用带时区时间 |
| 创建时间 | `created_at` 有 Python 默认值 | 新表可沿用应用层 UTC 默认值，但建议新表设为 `NOT NULL` |
| 更新时间 | 当前 User、Item 没有 `updated_at` | 新表需要新增 `updated_at`，这是合理的模型扩展 |

依据：`backend/app/models.py:8-9`、`backend/app/models.py:51-55`、`backend/app/models.py:87-93`、`backend/app/alembic/versions/fe56fa70289e_add_created_at_to_user_and_item.py:20-23`。

### 1.4 外键、Relationship 和删除方式

现有 Item 与 User 的关系是：

- `Item.owner_id` 非空；
- 外键为 `user.id`；
- 外键设置 `ondelete="CASCADE"`；
- `User.items` 设置 `cascade_delete=True`；
- 删除 User 时，现有 API 还会显式删除该用户的 Item。

依据：`backend/app/models.py:55`、`backend/app/models.py:90-93`、`backend/app/api/routes/users.py:214-231`、`backend/app/alembic/versions/1a31ce608336_add_cascade_delete_relationships.py:20-26`。

这是“用户拥有 Item，用户删除后 Item 无独立价值”的语义，**不能复用于设备负责人**。设备负责人的正确数据库语义应是“删除用户时把负责人置空，设备继续存在”。

### 1.5 CRUD 与 Schema 规范

- 创建时使用 `Model.model_validate(...)`、`session.add()`、`session.commit()`、`session.refresh()`。
- 更新时使用 `model_dump(exclude_unset=True)` 和 `sqlmodel_update()`。
- 列表响应使用 `{data, count}` 包装。
- 路由直接返回 ORM 模型，由 FastAPI 的 `response_model` 完成序列化。

依据：`backend/app/crud.py:10-31`、`backend/app/crud.py:63-68`、`backend/app/api/routes/items.py:15-44`、`backend/app/api/routes/items.py:76-103`。

### 1.6 枚举与约束现状

当前项目没有 Python 枚举、数据库枚举、`CheckConstraint` 或 `UniqueConstraint` 的既有示例。现有唯一性和长度主要通过在 SQLModel `Field` 中声明 `unique=True`、`index=True`、`max_length` 实现。

依据：`backend/app/models.py:13-17`、`backend/app/models.py:69-93`。

因此，Day 5 不应盲目引入 PostgreSQL 原生 Enum。建议使用受控字符串值加数据库 `CHECK` 约束，迁移成本更低，也和当前模型风格更接近。

### 1.7 迁移规范

- Alembic 直接读取 `SQLModel.metadata` 作为 autogenerate 目标。
- 迁移 URL 来自应用配置。
- 历史迁移显式处理 PostgreSQL UUID、外键和时间字段。
- 当前迁移链最后一个是 `fe56fa70289e`，但本报告没有执行 Alembic 命令或连接数据库确认线上 revision。

依据：`backend/app/alembic/env.py:22-25`、`backend/app/alembic/env.py:33-34`、`backend/app/alembic/versions/d98dd8ec85a3_edit_replace_id_integers_in_all_models_.py:21-52`、`backend/app/alembic/versions/fe56fa70289e_add_created_at_to_user_and_item.py:1-18`。

### 1.8 对现有规范的两点补充建议

1. 新表的 `created_at`、`updated_at` 建议设为 `NOT NULL`。现有 User、Item 的 `created_at` 是可空类型，但新表没有历史数据兼容负担，不应继续扩大这一弱约束。
2. 多单词表建议显式指定 snake_case 表名，例如 `device_category`、`device_category_link`。现有模型没有多单词表可参考，显式命名可避免 SQLModel 推断出不易阅读的表名。

## 2. Device 字段设计

### 2.1 字段表

| 字段 | 建议 Python 类型 | 数据库类型 | 可空 | 长度/默认值 | 索引与约束 | 评估 |
|---|---|---:|---:|---|---|---|
| `id` | `uuid.UUID` | UUID | 否 | `uuid4` | 主键 | 与 User、Item 一致 |
| `device_code` | `str` | VARCHAR(64) | 否 | 1-64 字符 | 唯一索引、非空、非纯空白 | 设备业务编号，适合独立唯一键；建议保存前去除首尾空白 |
| `name` | `str` | VARCHAR(255) | 否 | 1-255 字符 | 非空、非纯空白 | 名称可重复，不设唯一约束 |
| `model` | `str \| None` | VARCHAR(128) | 是 | 最大 128 字符 | 无 | 型号不是所有设备都有，允许为空 |
| `manufacturer` | `str \| None` | VARCHAR(255) | 是 | 最大 255 字符 | 无 | 与项目现有长文本长度一致 |
| `location` | `str \| None` | VARCHAR(255) | 是 | 最大 255 字符 | 无 | 第一版只保存位置文本；不引入部门或位置主数据 |
| `purchase_date` | `date \| None` | DATE | 是 | 无 | 无 | 购买行为通常只需要日期，不需要时刻 |
| `commissioned_at` | `date \| None` | DATE | 是 | 无 | 无 | 业务描述是“投入使用日期”，建议先用 DATE；若必须记录具体时刻，再改用 TIMESTAMPTZ |
| `status` | `DeviceStatus` | VARCHAR(20) | 否 | 默认建议 `in_service` | 索引、`CHECK` 枚举值约束 | 状态适合作为筛选条件；默认值仍需业务确认 |
| `responsible_user_id` | `uuid.UUID \| None` | UUID | 是 | 默认 `NULL` | 外键 `user.id`、`ON DELETE SET NULL`、索引 | 每台设备最多一名负责人，允许暂不指定 |
| `notes` | `str \| None` | VARCHAR(2000) | 是 | 最大 2000 字符 | 无 | 第一版使用有上限的 VARCHAR；若后续需要长文本再评估 TEXT |
| `created_at` | `datetime` | TIMESTAMPTZ | 否 | UTC 当前时间 | 无 | 由应用层生成；新表建议非空 |
| `updated_at` | `datetime` | TIMESTAMPTZ | 否 | UTC 当前时间，更新时刷新 | 无 | ORM 更新时刷新；Alembic 不会为 `onupdate` 自动创建触发器 |

### 2.2 关键设计判断

- `device_code` 是业务标识，应唯一；不能用设备名称替代。
- 不建议把 `name` 设为唯一，因为不同设备可能同名，真正可区分的是编码、位置和型号。
- `model` 使用字段名本身是可行的；Pydantic 2 的保留前缀主要是 `model_`，不是精确名称 `model`。不过 API 层应避免再引入 `model_*` 形式的自定义字段。
- `responsible_user_id` 不参与 Device 的主键，也不替代设备编号。
- `status` 不应使用随意字符串；Pydantic 层限制可接收值，数据库层再用 `CHECK` 作为最后防线。
- `updated_at` 的 ORM `onupdate` 只覆盖经过 SQLAlchemy/SQLModel 的更新。若存在绕过 ORM 的 SQL 写入，后续再评估数据库触发器。

## 3. DeviceCategory 字段设计

### 3.1 字段表

| 字段 | 建议 Python 类型 | 数据库类型 | 可空 | 长度/默认值 | 索引与约束 | 评估 |
|---|---|---:|---:|---|---|---|
| `id` | `uuid.UUID` | UUID | 否 | `uuid4` | 主键 | 与现有模型一致 |
| `name` | `str` | VARCHAR(255) | 否 | 1-255 字符 | 唯一索引、非空、非纯空白 | 建议唯一，避免同一分类重复建档 |
| `description` | `str \| None` | VARCHAR(255) | 是 | 最大 255 字符 | 无 | 与 Item.description 的现有长度一致 |
| `created_at` | `datetime` | TIMESTAMPTZ | 否 | UTC 当前时间 | 无 | 新表建议非空 |
| `updated_at` | `datetime` | TIMESTAMPTZ | 否 | UTC 当前时间，更新时刷新 | 无 | 与 Device 一致 |

### 3.2 分类名称唯一性

建议对 `name` 设置唯一约束，原因如下：

- 分类是受控字典数据，重复分类会使筛选和统计失真。
- 分类名称重复后，业务上很难解释两个同名分类的差异。
- 唯一约束还能防止并发创建产生重复值。

建议在应用层先执行 `strip()`，并禁止空白名称。是否进一步做不区分大小写的唯一性，需要业务确认：

- 保守方案：数据库普通唯一约束，应用层统一清理空格。
- 更严格方案：PostgreSQL 对 `lower(btrim(name))` 建唯一索引，但会引入更复杂的迁移和查询约定。

### 3.3 分类删除

建议第一版采用“被设备引用时禁止删除”，即关联表到分类的外键使用 `ON DELETE RESTRICT`。这样不会因为删除一个分类而静默丢失设备的分类信息。

如果业务确实需要停用分类，后续可增加 `is_active`，而不是在第一版擅自引入软删除字段。

## 4. DeviceCategoryLink 多对多关联表

### 4.1 推荐结构

| 字段 | Python 类型 | 数据库类型 | 可空 | 约束 |
|---|---|---:|---:|---|
| `device_id` | `uuid.UUID` | UUID | 否 | 联合主键的一部分，外键 `device.id`，`ON DELETE CASCADE` |
| `category_id` | `uuid.UUID` | UUID | 否 | 联合主键的一部分，外键 `device_category.id`，`ON DELETE RESTRICT` |

### 4.2 联合主键还是代理主键

推荐联合主键 `(device_id, category_id)`：

- 关联表没有独立业务身份，不需要额外 UUID。
- 联合主键天然保证同一设备不会重复关联同一分类。
- 不需要再额外声明联合唯一约束。
- `(device_id, category_id)` 的主键索引可支持按设备查询分类。
- 为保证按分类查询设备，额外为 `category_id` 建普通索引。

如果严格追求“所有表都有 UUID 代理主键”，也可以使用 `id + UniqueConstraint(device_id, category_id)`，但会增加无业务意义的列和一次唯一索引，不建议作为首选。

### 4.3 外键删除行为

| 删除对象 | `device_id` 外键行为 | `category_id` 外键行为 | 结果 |
|---|---|---|---|
| 删除 Device | `CASCADE` | 不触发 | 设备及其关联行一起删除 |
| 删除 Category | 不触发 | `RESTRICT` | 仍有设备引用时拒绝删除分类 |
| 解除关联 | 不触发 | 不触发 | 只删除一条关联行，Device 和 Category 均保留 |

关联表第一版不需要 `created_at`。若未来需要记录“何时建立分类关联”，再单独增加审计字段或关联历史表。

## 5. User 与 Device 的关系设计

### 5.1 关系语义

- 一个 User 可以担任多台 Device 的负责人。
- 一台 Device 最多有一名 User 负责人。
- Device 的负责人允许为空。
- 不创建新用户表，也不复制用户姓名、邮箱等字段到 Device。

### 5.2 外键与 SQLAlchemy Relationship

建议：

- `Device.responsible_user_id: UUID | None`
- 数据库外键：`responsible_user_id -> user.id`
- 外键行为：`ON DELETE SET NULL`
- `responsible_user_id` 建普通索引
- `Device.responsible_user: User | None = Relationship(back_populates="responsible_devices")`
- `User.responsible_devices: list[Device] = Relationship(back_populates="responsible_user", passive_deletes=True)`
- 该 Relationship **不能**设置 `cascade_delete=True`

### 5.3 为什么不能用 CASCADE

现有 Item 的 `owner_id` 是“所有权/归属”关系，删除用户时删除其 Item 符合当前模板逻辑。设备负责人只是岗位责任关系，设备属于企业资产，不应随用户账号删除而消失。

因此数据库层必须使用 `ON DELETE SET NULL`。这会形成以下结果：

- 删除 User 后，Device 保留。
- 原负责人的 `responsible_user_id` 自动变为 `NULL`。
- 后续可为设备重新指定负责人。

### 5.4 对现有用户删除接口的影响

现有管理员删除用户接口会显式删除 Item，然后删除 User：

- `backend/app/api/routes/users.py:214-231`

引入 Device 时，不需要在该接口中删除 Device，也不应手工把设备删除。只要迁移真实创建了 `ON DELETE SET NULL`，用户删除流程即可保留设备并清空负责人。实施阶段还应为用户删除场景增加回归测试，确认：

1. User 被删除；
2. 原设备的 `responsible_user_id` 为 `NULL`；
3. 设备记录仍存在。

## 6. 设备状态设计

### 6.1 枚举值

| 值 | 中文含义 | 说明 |
|---|---|---|
| `in_service` | 运行中 | 设备可正常投入使用 |
| `idle` | 闲置 | 设备完好但当前未使用 |
| `maintenance` | 维修中 | 设备处于维修或保养过程 |
| `out_of_service` | 停机 | 非计划或计划停机，但尚未退役 |
| `retired` | 已退役 | 不再作为主要生产资产使用 |
| `scrapped` | 已报废 | 终止状态 |

### 6.2 存储建议

现有项目没有枚举先例。建议：

- Python 层定义 `DeviceStatus(StrEnum)`。
- 数据库列使用 `VARCHAR(20)`，不使用 PostgreSQL 原生 ENUM。
- 数据库增加 `CHECK (status IN (...))`。
- Pydantic Schema 直接使用 `DeviceStatus`，使 API 收到非法值时返回校验错误。
- 状态转移在 CRUD/Service 层校验，不使用数据库触发器。

原因：

- 新增或删除状态值时，普通 VARCHAR + CHECK 比 PostgreSQL 原生 ENUM 更容易迁移。
- DB CHECK 能兜底非法值，Pydantic 能提供更友好的 API 错误。
- 状态机属于业务流程，放在数据库触发器里会增加测试和运维成本。

### 6.3 建议的初始状态转移矩阵

以下为建议，不是已确认业务规则：

| 当前状态 | 建议允许迁移到 |
|---|---|
| `in_service` | `idle`、`maintenance`、`out_of_service`、`retired` |
| `idle` | `in_service`、`maintenance`、`out_of_service`、`retired` |
| `maintenance` | `in_service`、`idle`、`out_of_service`、`retired` |
| `out_of_service` | `maintenance`、`idle`、`retired` |
| `retired` | `scrapped` |
| `scrapped` | 无，终止状态 |

补充建议：

- 允许状态保持不变，使更新接口具备幂等性。
- 若需要“退役设备重新启用”，应由业务明确增加 `retired -> in_service` 或 `retired -> maintenance`。
- 不建议允许直接 `scrapped -> in_service`。
- 批量导入或管理员修正历史数据时，可在受控迁移/管理脚本中绕过状态转移规则，但正常 API 更新必须经过校验。

### 6.4 默认状态

建议创建时默认 `in_service`，但这是一项待确认业务决策。如果设备录入常发生在采购、安装阶段，也可能更适合默认 `idle` 或要求调用方明确传入状态。

## 7. 数据库约束与索引

### 7.1 推荐约束

| 约束名（建议） | 表 | 定义 | 目的 |
|---|---|---|---|
| `pk_device` | `device` | Primary Key (`id`) | 设备主键 |
| `uq_device_device_code` | `device` | Unique (`device_code`) | 设备编号唯一 |
| `ck_device_status` | `device` | `status IN (...)` | 限制设备状态值 |
| `ck_device_code_nonblank` | `device` | `btrim(device_code) <> ''` | 防止纯空白编号 |
| `ck_device_name_nonblank` | `device` | `btrim(name) <> ''` | 防止纯空白名称 |
| `fk_device_responsible_user_id_user` | `device` | `responsible_user_id -> user.id ON DELETE SET NULL` | 用户删除时保留设备 |
| `pk_device_category` | `device_category` | Primary Key (`id`) | 分类主键 |
| `uq_device_category_name` | `device_category` | Unique (`name`) | 分类名称唯一 |
| `ck_device_category_name_nonblank` | `device_category` | `btrim(name) <> ''` | 防止纯空白分类名 |
| `pk_device_category_link` | `device_category_link` | Primary Key (`device_id`, `category_id`) | 防止重复关联 |
| `fk_dcl_device_id_device` | `device_category_link` | `device_id -> device.id ON DELETE CASCADE` | 删除设备时清理关联 |
| `fk_dcl_category_id_category` | `device_category_link` | `category_id -> device_category.id ON DELETE RESTRICT` | 分类被引用时禁止删除 |

注意：现有项目没有 `CheckConstraint` 先例，但设备编码、名称和分类名称属于核心字典/标识数据，新增数据库级非空白检查是合理的加固。最终命名可在迁移实现时按统一前缀调整。

### 7.2 推荐索引

| 索引 | 表 | 类型 | 用途 |
|---|---|---|---|
| `ix_device_device_code` | `device` | Unique | 编码唯一查询 |
| `ix_device_responsible_user_id` | `device` | B-tree | 查询某用户负责的设备、支持外键更新/删除 |
| `ix_device_status` | `device` | B-tree | 按状态筛选设备 |
| `ix_device_category_name` | `device_category` | Unique | 分类名称唯一查询 |
| `ix_dcl_category_id` | `device_category_link` | B-tree | 反向查询某分类下设备、支持分类删除检查 |

说明：

- `(device_id, category_id)` 联合主键索引可支持按 `device_id` 查询。
- PostgreSQL 不会自动为所有外键列创建索引。`category_id` 是联合主键的第二列，反向查询和 `RESTRICT` 检查需要额外索引。
- `created_at`、`updated_at`、`purchase_date`、`commissioned_at` 第一版不默认建索引。只有出现明确列表排序或范围查询需求后再添加。
- `status` 是低基数字段，单列索引是否有效取决于数据量和查询模式。若后续常用“状态 + 分类”或“状态 + 位置”组合筛选，应重新评估组合索引。

## 8. 删除策略

### 8.1 总表

| 操作 | 推荐数据库行为 | 推荐 API 行为 | 原因 |
|---|---|---|---|
| 删除 Device | 关联表 `device_id` 外键 `CASCADE` | 正常删除前检查未来可能出现的工单/履历依赖 | 关联行没有独立价值；但设备本身可能有资产历史 |
| 删除 DeviceCategory | 关联表 `category_id` 外键 `RESTRICT` | 被引用时返回 `409 Conflict`，提示先解除关联 | 防止设备分类信息被静默清除 |
| 删除负责人 User | Device 外键 `SET NULL` | 不删除 Device，必要时记录审计日志 | 账号责任关系不应决定资产生存 |
| 解除 Device-Category 关联 | 只删除关联表记录 | 提供单独解绑操作 | 不删除 Device 或 Category |

### 8.2 删除设备

数据库层面建议：

- 删除 Device 时，关联表记录通过 `ON DELETE CASCADE` 清理。
- 不应级联删除设备分类本身。

业务层面建议：

- `retired`、`scrapped` 状态本身已表达设备生命周期，正常业务应优先保留设备记录，而不是直接删除。
- 第一版若确实提供删除接口，应限制为管理员操作，并明确仅用于误录或确认无历史价值的记录。
- 当后续加入维修工单、巡检、备件更换等表后，这些表不应因删除 Device 而级联丢失历史。届时应改用 `RESTRICT` 或设备软删除策略。

### 8.3 删除分类

推荐 `RESTRICT`，而不是 `CASCADE`：

- `CASCADE` 只会删除关联行，Device 仍在，但设备的分类信息被静默移除。
- `RESTRICT` 会迫使调用方明确先解除关系或确认分类不再使用。
- 使用 ORM Relationship 时，应配置 `passive_deletes="all"`，避免 ORM 在删除 Category 前自行清空关联行，从而绕过数据库 `RESTRICT`。

建议 API 在删除前统计关联设备；若有引用，返回 `409 Conflict`，而不是把数据库 `IntegrityError` 直接暴露给客户端。

### 8.4 删除负责人

推荐 `SET NULL`：

- 用户被删除后设备仍在。
- 设备的负责人字段变为空。
- 不会误删设备。
- 若业务需要保留“历史负责人是谁”，应新增单独的负责人变更审计表；不能依赖 User 外键保留已删除用户。

### 8.5 解除设备与分类的关联

解除关联只删除 `device_category_link` 中的一行，不改变 Device 和 DeviceCategory。应使用业务幂等语义：

- 删除不存在的关联返回成功或 `404`，由 API 规范统一决定。
- 重复解除不应误删其他数据。

## 9. SQLAlchemy 模型结构示意

以下代码仅用于表达推荐结构。实际实现时，需要结合 SQLModel 自动生成结果、Alembic 校验和静态类型检查调整细节。

```python
import uuid
from datetime import UTC, date, datetime
from enum import StrEnum

from sqlalchemy import CheckConstraint, String
from sqlmodel import Field, Relationship, SQLModel


def get_datetime_utc() -> datetime:
    return datetime.now(UTC)


class DeviceStatus(StrEnum):
    in_service = "in_service"
    idle = "idle"
    maintenance = "maintenance"
    out_of_service = "out_of_service"
    retired = "retired"
    scrapped = "scrapped"


class DeviceCategoryBase(SQLModel):
    name: str = Field(min_length=1, max_length=255, unique=True, index=True)
    description: str | None = Field(default=None, max_length=255)


class DeviceCategoryLink(SQLModel, table=True):
    __tablename__ = "device_category_link"

    device_id: uuid.UUID = Field(
        foreign_key="device.id",
        primary_key=True,
        ondelete="CASCADE",
    )
    category_id: uuid.UUID = Field(
        foreign_key="device_category.id",
        primary_key=True,
        ondelete="RESTRICT",
        index=True,
    )


class DeviceCategory(DeviceCategoryBase, table=True):
    __tablename__ = "device_category"

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    created_at: datetime = Field(
        default_factory=get_datetime_utc,
        nullable=False,
    )
    updated_at: datetime = Field(
        default_factory=get_datetime_utc,
        nullable=False,
        sa_column_kwargs={"onupdate": get_datetime_utc},
    )

    devices: list["Device"] = Relationship(
        back_populates="categories",
        link_model=DeviceCategoryLink,
        passive_deletes="all",
    )


class DeviceBase(SQLModel):
    device_code: str = Field(min_length=1, max_length=64, unique=True, index=True)
    name: str = Field(min_length=1, max_length=255)
    model: str | None = Field(default=None, max_length=128)
    manufacturer: str | None = Field(default=None, max_length=255)
    location: str | None = Field(default=None, max_length=255)
    purchase_date: date | None = None
    commissioned_at: date | None = None
    status: DeviceStatus = Field(
        default=DeviceStatus.in_service,
        sa_type=String(20),
        index=True,
    )
    notes: str | None = Field(default=None, max_length=2000)


class Device(DeviceBase, table=True):
    __tablename__ = "device"
    __table_args__ = (
        CheckConstraint(
            "status IN ("
            "'in_service', 'idle', 'maintenance', "
            "'out_of_service', 'retired', 'scrapped'"
            ")",
            name="ck_device_status",
        ),
    )

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    responsible_user_id: uuid.UUID | None = Field(
        default=None,
        foreign_key="user.id",
        ondelete="SET NULL",
        index=True,
    )
    created_at: datetime = Field(
        default_factory=get_datetime_utc,
        nullable=False,
    )
    updated_at: datetime = Field(
        default_factory=get_datetime_utc,
        nullable=False,
        sa_column_kwargs={"onupdate": get_datetime_utc},
    )

    responsible_user: User | None = Relationship(
        back_populates="responsible_devices",
    )
    categories: list[DeviceCategory] = Relationship(
        back_populates="devices",
        link_model=DeviceCategoryLink,
        passive_deletes="all",
    )
```

现有 User 模型需要增量增加：

```python
class User(UserBase, table=True):
    # 保留现有字段
    responsible_devices: list["Device"] = Relationship(
        back_populates="responsible_user",
        passive_deletes=True,
    )
```

该关系不得设置 `cascade_delete=True`。

### 9.1 实施时需特别验证的 SQLModel 细节

1. `DeviceStatus` 到数据库 VARCHAR 的映射是否会生成预期的 `String(20)`；必要时在 `Field` 上显式指定 `sa_type`。
2. 联合主键模型在 Alembic autogenerate 中是否生成 `PrimaryKeyConstraint("device_id", "category_id")`，而不是两个独立主键。
3. `link_model` 关系是否生成正确的外键和反向关系。示意代码把关联模型放在 Category 之前，避免引用尚未定义的类。
4. `passive_deletes="all"` 是否覆盖多对多关联删除，确保 Device 删除走数据库 CASCADE、Category 删除走数据库 RESTRICT。
5. `sa_column_kwargs={"onupdate": ...}` 是否按当前 SQLModel 版本正确传递。当前安装版本支持 `sa_column_kwargs` 和 `onupdate`，但仍应以迁移 diff 和测试结果为准。
6. 使用前向引用 `User`、`Device` 时，需要确认模型导入顺序和 Python 3.14 注解求值行为；必要时使用字符串类型注解。

## 10. Pydantic Schema 设计建议

### 10.1 延续现有命名

建议继续使用：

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

这与现有 `ItemBase`、`ItemCreate`、`ItemUpdate`、`ItemPublic`、`ItemsPublic` 的模式一致，依据：`backend/app/models.py:69-105`。

### 10.2 Device Schema 建议

`DeviceCreate`：

- 继承 `DeviceBase`。
- 增加可空 `responsible_user_id: UUID | None = None`。
- 增加 `category_ids: list[UUID] = Field(default_factory=list)`，由 CRUD/Service 创建关联。
- 不接收 `id`、`created_at`、`updated_at`。

`DeviceUpdate`：

- 所有业务字段可选，包括 `responsible_user_id`、`category_ids`。
- 使用 `model_dump(exclude_unset=True)` 保留“未传字段不更新”的语义。
- 允许显式传 `responsible_user_id=None` 解除负责人。
- `category_ids` 不建议直接作为 SQLModel 表字段，而由服务层同步关联表。
- `device_code`、`name`、`status` 等数据库非空字段应区分“未传”和“显式传 null”；显式 null 应返回校验错误，而不是交给数据库产生 500。

`DevicePublic`：

- 包含 `DeviceBase` 字段。
- 包含 `id`、`responsible_user_id`、`created_at`、`updated_at`。
- 可包含轻量的 `responsible_user` 摘要或 `categories` 摘要，但应避免把 User 的敏感字段暴露出去。
- 如果返回 `categories`，应使用独立 `DeviceCategoryPublic`，不要直接序列化带 `devices` 反向关系的 ORM 对象。

`DevicesPublic`：

- `data: list[DevicePublic]`
- `count: int`

### 10.3 DeviceCategory Schema 建议

`DeviceCategoryCreate`：

- `name` 必填，1-255 字符。
- `description` 可空。

`DeviceCategoryUpdate`：

- `name: str | None`
- `description: str | None`

`DeviceCategoryPublic`：

- `id`、`name`、`description`、`created_at`、`updated_at`

`DeviceCategoriesPublic`：

- `data: list[DeviceCategoryPublic]`
- `count: int`

### 10.4 输入清洗建议

建议复用 Pydantic 校验器或共享清洗函数：

- 对所有名称、编号、型号、厂家、位置执行首尾空白清理。
- `device_code` 清理后不能为空。
- `name` 清理后不能为空。
- 可选文本清理后为空时保存为 `NULL`，不要让数据库同时存在 `""` 和 `NULL` 两种“空值”。
- 是否将 `device_code` 自动转为大写，需要业务确认；如果确认，应在创建和查询使用同一规范化规则。

### 10.5 并发与唯一冲突

即使 Schema 允许提交，也必须依赖数据库唯一约束处理并发。CRUD/Service 应捕获唯一约束冲突并返回明确的 `409 Conflict`，不能只先查询再插入。

## 11. Alembic 迁移注意事项

### 11.1 迁移顺序

新迁移应作为当前迁移链的下一版本，按以下顺序创建：

1. `device_category`
2. `device`
3. `device_category_link`

原因是关联表同时依赖前两张表。

### 11.2 创建表时的要求

- `device.id`、`device_category.id` 使用 PostgreSQL UUID，并通过应用层 `uuid4` 生成；若项目坚持数据库级默认值，可继续使用 `uuid_generate_v4()`，但不要在同一列同时依赖两套默认值与业务假设。
- `purchase_date`、`commissioned_at` 使用 `sa.Date()`。
- `created_at`、`updated_at` 使用 `sa.DateTime(timezone=True)`。
- `status` 使用 `sa.String(length=20)` 并加 `CheckConstraint`。
- `device_code`、`responsible_user_id`、`status`、`device_category.name`、关联表 `category_id` 的索引必须显式存在。
- `device.responsible_user_id` 外键必须写 `ondelete="SET NULL"`。
- 关联表 `device_id` 写 `ondelete="CASCADE"`。
- 关联表 `category_id` 写 `ondelete="RESTRICT"`。
- 约束建议显式命名，避免自动生成名称在后续迁移中难以定位。

### 11.3 不应做的事

- 不调用 `SQLModel.metadata.create_all()` 代替迁移。
- 不在本次设计阶段执行 `alembic revision --autogenerate` 或 `alembic upgrade`。
- 不引入数据库原生 ENUM，除非后续明确接受 ENUM 值迁移成本。
- 不为了兼容 Item 的错误删除语义，把负责人外键设置为 `CASCADE`。
- 不把 `updated_at` 的 ORM `onupdate` 误认为数据库会自动更新。

### 11.4 实施阶段验证

生成迁移后至少检查：

1. 表名和列类型是否与模型一致。
2. 联合主键是否只有一组。
3. 所有 `ondelete` 是否真实写入 DDL。
4. `CHECK` 约束是否包含全部六个状态。
5. 唯一索引和普通索引是否数量、列顺序正确。
6. downgrade 是否按“关联表 -> device -> device_category”的顺序删除。
7. 在隔离测试数据库中运行迁移，禁止对正式数据执行未审查迁移。

## 12. 尚需用户确认的业务问题

| 优先级 | 问题 | 当前建议 | 影响 |
|---|---|---|---|
| 高 | Device 创建时默认状态是什么？ | 默认 `in_service` | 影响 Schema 默认值和录入流程 |
| 高 | 设备是否必须至少关联一个分类？ | 第一版允许零个，由应用层提示 | 多对多表本身无法简单保证“至少一个”，需要额外业务校验 |
| 高 | 删除设备是物理删除，还是仅允许退役/报废？ | 正常资产历史建议不物理删除；误录才管理员删除 | 直接影响 API、审计和未来工单外键 |
| 高 | 分类被设备引用时能否删除？ | 禁止删除；无引用时允许删除 | 决定 `RESTRICT` 与 API 冲突处理 |
| 中 | 分类名称是否需要不区分大小写唯一？ | 第一版普通唯一，先清空首尾空格 | 影响唯一索引定义和查询规则 |
| 中 | 设备编号是否需要统一大写或固定格式？ | 清理首尾空格，暂不强制大小写 | 影响规范化、唯一性和外部系统对接 |
| 中 | 负责人是否只能是 `is_active=True` 的用户？ | 创建/更新时校验 User 存在；是否启用建议确认 | 影响负责人分配规则 |
| 中 | `commissioned_at` 只需要日期还是需要具体时刻？ | 先使用 DATE | 影响字段类型和前端录入精度 |
| 低 | 设备名称是否需要普通索引？ | 第一版不建，等出现精确查询需求再评估 | 避免无依据增加索引 |
| 低 | 分类是否需要“停用”状态？ | 第一版不增加 | 若需要保留历史分类又禁止新关联，应增加 `is_active` |

## 推荐数据模型关系图

```mermaid
erDiagram
    USER o|--o{ DEVICE : "responsible_for (nullable)"
    DEVICE ||--o{ DEVICE_CATEGORY_LINK : "has"
    DEVICE_CATEGORY ||--o{ DEVICE_CATEGORY_LINK : "classifies"

    USER {
        uuid id PK
        string email UK
        string full_name
        boolean is_active
    }

    DEVICE {
        uuid id PK
        string device_code UK
        string name
        string model
        string manufacturer
        string location
        date purchase_date
        date commissioned_at
        string status
        uuid responsible_user_id FK
        string notes
        timestamptz created_at
        timestamptz updated_at
    }

    DEVICE_CATEGORY {
        uuid id PK
        string name UK
        string description
        timestamptz created_at
        timestamptz updated_at
    }

    DEVICE_CATEGORY_LINK {
        uuid device_id PK, FK
        uuid category_id PK, FK
    }
```

关系含义：

- `USER` 与 `DEVICE`：一名负责人可以关联零到多台设备；每台设备最多关联零或一名负责人。
- `DEVICE` 与 `DEVICE_CATEGORY`：多对多。
- `DEVICE_CATEGORY_LINK`：联合主键保证同一设备-分类组合只出现一次。

## 下一步实施顺序

1. **确认业务问题**：优先确认默认状态、分类是否必选、设备删除策略、分类删除策略、负责人是否必须启用。
2. **定义领域枚举和 Schema**：实现 `DeviceStatus`、Device/Category 的 Base/Create/Update/Public 模型，并加入文本清洗校验。
3. **实现 SQLModel 表模型**：加入 Device、DeviceCategory、DeviceCategoryLink，并在 User 上增加 `responsible_devices` 关系。
4. **生成并人工审查 Alembic 迁移**：先检查 SQL，再在隔离测试数据库中验证升级和回滚，不在本设计阶段执行。
5. **实现 CRUD/Service**：覆盖唯一冲突、负责人存在性、分类关联同步、删除分类时被引用检查、状态转移校验。
6. **实现 API 路由**：设备 CRUD、分类 CRUD、设备分类绑定/解绑；统一 404、409 和权限语义。
7. **补齐测试**：至少覆盖 UUID/时间戳、唯一约束、多对多重复关联、删除 Device、删除 Category、删除 User 后 Device 保留且负责人置空、非法状态和非法状态迁移。
8. **前端与 OpenAPI 客户端**：后端稳定后重新生成客户端，再实现设备列表、筛选、详情和分类管理界面。
