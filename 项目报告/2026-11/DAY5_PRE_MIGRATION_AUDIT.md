# Day 5 Phase 2：设备模型迁移前最终审计

> 审计日期：2026-11-12
>
> 审计性质：只读代码与迁移文件审计。
>
> 审计范围：`backend/app/models.py`、`backend/app/alembic/versions/`、`backend/app/alembic/env.py`、`backend/pyproject.toml`、Alembic 配置及迁移历史。
>
> 未读取 `.env`，未连接数据库，未执行迁移，未修改源代码或迁移文件。本次只新增本报告。

## 1. 审计结论

**结论：在满足迁移前环境核对条件后，允许进入数据库迁移阶段。**

本次未发现 Critical 或 High 级别的代码级阻断问题。主要结论如下：

- Alembic revision 链为单链、单一 head。
- 新迁移 `b7d4e9f2a1c3` 的 `down_revision = "fe56fa70289e"` 正确。
- 迁移历史最终将 `user.id` 定义为 UUID 主键，Device 负责人外键类型匹配。
- Device、DeviceCategory、DeviceCategoryLink 的 3 张表、20 个字段、5 个索引、主键、外键、CHECK 和 server default 与 SQLModel metadata 静态结构一致。
- 设备编号在 DeviceCreate、DeviceUpdate 和 Device 表模型经由 Schema 持久化的路径中统一执行 `strip().upper()`。
- ORM 关系映射可正常完成，没有循环导入或 mapper 配置失败。
- User 到 Device 的关系没有删除级联；多对多关系使用数据库侧删除语义。
- downgrade 覆盖全部新表和新索引，删除顺序完整。

允许进入迁移阶段不等于允许直接在生产库执行。实际执行前仍应先确认目标数据库的当前 revision 和 schema，并在隔离数据库中验证升级与回滚。

## 2. 发现的问题及严重程度

### 2.1 问题清单

| 编号 | 严重程度 | 问题 | 影响 | 建议 |
|---|---|---|---|---|
| F-01 | Medium | 负责人 `is_active=True` 规则尚未实现 | DB 外键只能保证 User 存在，不能阻止把停用用户设为负责人 | 在设备 CRUD/API 阶段使用数据库会话校验 User 存在且启用；这是 API 发布前的阻断项，不影响本迁移本身创建表 |
| F-02 | Medium（流程） | 新迁移文件当前未被 Git 跟踪 | 如果构建或部署只从已跟踪文件打包，迁移将不会进入发布物 | 人工审核后按项目流程纳入版本控制；本次遵守限制，未执行 Git add |
| F-03 | Low | 直接实例化 `Device(...)` 可绕过 Pydantic 字段验证 | `Device(device_code=" eq-001 ")` 可暂时保留原值；数据库大写 CHECK 会阻止持久化，但可能表现为数据库错误而非 Schema 错误 | 后续 CRUD 必须使用 `Device.model_validate(device_create)` 或先经过 DeviceCreate/DeviceUpdate；不要直接从未清洗输入构造表模型 |
| F-04 | Low | `created_at`、`updated_at` 只有 Python/ORM 默认值，没有数据库默认值或触发器 | 绕过 ORM 的 SQL 插入若省略时间字段会因 NOT NULL 失败；原始 SQL 更新不会自动触发 ORM `onupdate` | 保持所有业务写入经过 ORM；若未来存在批量 SQL 或外部写入，再评估 server default/trigger |
| F-05 | Low | 查询路径的编号规范化尚无可审计的调用点 | 当前没有设备查询 CRUD/API，无法验证未来查询是否真的使用 `normalize_device_code()` | 后续所有按编号查询、冲突检查必须调用同一函数，并增加规范化查询测试 |
| F-06 | Low（工具） | `backend/pyproject.toml` 默认 Ruff/MyPy 排除 `alembic` | 常规 `ruff check` 不会自动检查迁移文件 | CI 或本地检查应显式对 `backend/app/alembic` 运行 Ruff/isolated check；本次已手工执行 |

### 2.2 没有发现的问题

- 没有发现多个 Alembic head。
- 没有发现新迁移接错父 revision。
- 没有发现设备外键错误引用整数 user.id。
- 没有发现 Device 关系上的 ORM 删除级联。
- 没有发现 category 外键误用 CASCADE。
- 没有发现 downgrade 遗漏新表或新索引。
- 没有发现迁移中调用 `SQLModel.metadata.create_all()`。
- 没有发现公开 Schema 暴露 User 的敏感字段。

## 3. Revision 链审计

### 3.1 完整静态链

```text
e2412789c190
  -> 9c0a54914c78
  -> d98dd8ec85a3
  -> 1a31ce608336
  -> fe56fa70289e
  -> b7d4e9f2a1c3
```

审计结果：

- 所有 revision ID 唯一。
- 当前唯一 head 为 `b7d4e9f2a1c3`。
- 新迁移的 `down_revision` 为 `fe56fa70289e`。
- 新迁移没有子 revision。

依据：

- `backend/app/alembic/versions/b7d4e9f2a1c3_add_device_management_models.py:14-15`
- `backend/app/alembic/versions/fe56fa70289e_add_created_at_to_user_and_item.py:14-15`
- 其余迁移文件的 revision 常量。

### 3.2 Alembic 配置

- `backend/alembic.ini:5` 将 `script_location` 指向 `app/alembic`。
- `backend/app/alembic/env.py:22-25` 导入 `app.models` 并将其 `SQLModel.metadata` 设置为 autogenerate 目标。
- `backend/app/alembic/env.py:49-77` 在离线和在线模式均设置 `compare_type=True`。
- 配置中没有额外的 `version_locations`，因此版本目录默认为 `backend/app/alembic/versions/`。

审计未发现多版本目录、分支标签或 depends_on 造成的分支链问题。

## 4. user 表及主键实际定义

### 4.1 迁移历史

初始版本 `e2412789c190`：

- 创建 `user` 表；
- 当时 `user.id` 为 `Integer`；
- 初始主键为 `id`。

依据：`backend/app/alembic/versions/e2412789c190_initialize_models.py:21-33`。

后续版本 `d98dd8ec85a3`：

- 创建 `new_id`，类型为 `postgresql.UUID(as_uuid=True)`；
- 为现有用户填充 UUID；
- 删除旧的 Integer `id`；
- 将 `new_id` 重命名为 `id`；
- 创建名为 `user_pkey` 的主键，列为 `user.id`。

依据：`backend/app/alembic/versions/d98dd8ec85a3_edit_replace_id_integers_in_all_models_.py:21-55`。

后续迁移没有再次改变 `user.id` 的类型或主键定义。

### 4.2 当前迁移链上的有效定义

| 项 | 有效定义 |
|---|---|
| 表名 | `user` |
| 主键列 | `id` |
| 主键类型 | PostgreSQL UUID |
| 主键约束名 | `user_pkey` |
| 应用模型 | `User.id: uuid.UUID` |
| Device 外键类型 | `postgresql.UUID(as_uuid=True)` |

依据：

- `backend/app/models.py:66-74`
- `backend/app/alembic/versions/d98dd8ec85a3_edit_replace_id_integers_in_all_models_.py:44-51`
- `backend/app/alembic/versions/b7d4e9f2a1c3_add_device_management_models.py:57`、`80-85`

结论：`device.responsible_user_id -> user.id` 的外键类型匹配，没有 Integer/UUID 混用风险。

注意：以上是迁移脚本推导出的目标 schema，不代表已经读取线上数据库实际 schema。

## 5. SQLModel metadata 与迁移草案比对

### 5.1 表与字段

静态比对覆盖 3 张表、20 个字段，全部匹配：

| 表 | 字段数 | 结果 |
|---|---:|---|
| `device` | 13 | 匹配 |
| `device_category` | 5 | 匹配 |
| `device_category_link` | 2 | 匹配 |

类型比对结果：

| 模型语义 | SQLModel metadata | 迁移草案 | 有效 DDL |
|---|---|---|---|
| UUID | SQLModel UUID 类型 | `postgresql.UUID(as_uuid=True)` | UUID |
| 可变长度文本 | `AutoString(length=N)` | `sa.String(length=N)` | VARCHAR(N) |
| 状态 | `String(length=20)` | `sa.String(length=20)` | VARCHAR(20) |
| 日期 | `Date()` | `sa.Date()` | DATE |
| 时间 | `UTCDateTime()`，timezone=True | `sa.DateTime(timezone=True)` | TIMESTAMP WITH TIME ZONE |

`AutoString(N)` 与 `String(N)` 只是 SQLModel/SQLAlchemy 的表示差异，生成的有效 PostgreSQL 类型一致。

### 5.2 Device 字段

| 字段 | Nullable | 默认值 | 模型/迁移一致 |
|---|---:|---|---|
| `id` | 否 | Python `uuid4` | 是 |
| `device_code` | 否 | 无 | 是 |
| `name` | 否 | 无 | 是 |
| `model` | 是 | `NULL` | 是 |
| `manufacturer` | 是 | `NULL` | 是 |
| `location` | 是 | `NULL` | 是 |
| `purchase_date` | 是 | `NULL` | 是 |
| `commissioned_at` | 是 | `NULL` | 是 |
| `status` | 否 | Python `idle` + DB server default `idle` | 是 |
| `responsible_user_id` | 是 | `NULL` | 是 |
| `notes` | 是 | `NULL` | 是 |
| `created_at` | 否 | Python UTC 当前时间 | 结构一致，DDL 无默认值 |
| `updated_at` | 否 | Python UTC 当前时间 + ORM onupdate | 结构一致，DDL 无默认值/触发器 |

### 5.3 DeviceCategory 字段

| 字段 | Nullable | 模型/迁移一致 |
|---|---:|---|
| `id` | 否 | 是 |
| `name` | 否 | 是 |
| `description` | 是 | 是 |
| `created_at` | 否 | 是 |
| `updated_at` | 否 | 是 |

### 5.4 DeviceCategoryLink 字段

| 字段 | Nullable | 主键 | 模型/迁移一致 |
|---|---:|---:|---|
| `device_id` | 否 | 是 | 是 |
| `category_id` | 否 | 是 | 是 |

联合主键为 `(device_id, category_id)`，没有代理主键。

### 5.5 表示层差异

以下差异不构成实际 schema drift：

1. 模型中的 PK/FK 约束名在 metadata 中通常为 `None`，迁移中显式命名。功能列和引用目标一致。
2. 列顺序在模型 metadata 与迁移中略有不同。PostgreSQL 列顺序不影响约束和查询正确性。
3. 模型使用 `AutoString`、`UTCDateTime` 等 SQLModel 类型包装，迁移使用底层 SQLAlchemy 类型。有效 DDL 一致。
4. `created_at`、`updated_at` 的 Python 默认值和 ORM `onupdate` 不会由 Alembic 自动写入数据库 DDL，这是现有项目的一贯模式。

## 6. 外键、索引、CHECK 和默认值

### 6.1 外键

| 外键 | 目标 | `ondelete` | 审计结果 |
|---|---|---|---|
| `device.responsible_user_id` | `user.id` | `SET NULL` | 正确 |
| `device_category_link.device_id` | `device.id` | `CASCADE` | 正确 |
| `device_category_link.category_id` | `device_category.id` | `RESTRICT` | 正确 |

负责人外键 nullable，User 删除后设备保留。

### 6.2 索引

| 索引 | 列 | 唯一 | 模型/迁移一致 |
|---|---|---:|---|
| `ix_device_device_code` | `device_code` | 是 | 是 |
| `ix_device_responsible_user_id` | `responsible_user_id` | 否 | 是 |
| `ix_device_status` | `status` | 否 | 是 |
| `ix_device_category_name` | `name` | 是 | 是 |
| `ix_device_category_link_category_id` | `category_id` | 否 | 是 |

联合主键索引可支持按 `device_id` 查询，额外 `category_id` 索引支持反向查询。

### 6.3 CHECK

| CHECK | 表 | 模型/迁移一致 |
|---|---|---|
| `ck_device_status` | `device` | 是 |
| `ck_device_code_nonblank` | `device` | 是 |
| `ck_device_code_normalized` | `device` | 是 |
| `ck_device_name_nonblank` | `device` | 是 |
| `ck_device_category_name_nonblank` | `device_category` | 是 |

状态 CHECK 覆盖全部六个允许值。

### 6.4 默认值

- Device 状态的 Python 默认值为 `DeviceStatus.idle`。
- 数据库 `status` 列的 server default 为 `idle`。
- Python UUID 和 UTC 时间默认值不会成为数据库 server default。
- 数据库 timestamp 没有触发器。

## 7. 设备编号规范化审计

### 7.1 应用层实现

共享函数：

```python
def normalize_device_code(value: str) -> str:
    return value.strip().upper()
```

位置：`backend/app/models.py:15-16`。

### 7.2 创建路径

`DeviceBase` 的 before validator 调用共享函数，DeviceCreate 继承该验证。

位置：`backend/app/models.py:223-244`。

内存审计结果：

- `eq-001` -> `EQ-001`
- ` Eq-001 ` -> `EQ-001`
- `EQ-001` -> `EQ-001`
- 空字符串和纯空白被拒绝
- `Device.model_validate(DeviceCreate(...))` 持久化路径保持 `EQ-001`

### 7.3 更新路径

`DeviceUpdate` 独立调用同一共享函数。

位置：`backend/app/models.py:314-332`。

显式 null、空字符串和纯空白仍会被 Schema 拒绝。

### 7.4 数据库兜底

迁移和模型均有：

```sql
CHECK (device_code = upper(btrim(device_code)))
```

位置：

- `backend/app/models.py:269-272`
- 新迁移文件 `72-75`

### 7.5 残余风险

- 直接构造 `Device(device_code=" eq-001 ")` 时，SQLModel 表模型实例可能不触发 before validator；数据库 CHECK 会阻止持久化。
- 当前不存在设备查询 CRUD/API，查询规范化无法做端到端验证。
- 后续 CRUD 必须调用 `normalize_device_code()`，并使用 `Device.model_validate(...)` 或 Schema 转换路径。

## 8. ORM 关系映射与级联审计

### 8.1 映射结果

`configure_mappers()` 成功，以下双向关系均能解析：

- `User.responsible_devices` <-> `Device.responsible_user`
- `DeviceCategory.devices` <-> `Device.categories`

### 8.2 级联

| 关系 | delete cascade | passive_deletes | 审计结果 |
|---|---|---|---|
| User -> Device | 无 | `True` | 不会级联删除 Device |
| Device -> responsible_user | 无 | 默认 | 删除 User 由 FK SET NULL |
| DeviceCategory -> Device | 无 | `"all"` | 删除由 DB RESTRICT 决定 |
| Device -> DeviceCategory | 无 | `"all"` | 删除由 DB CASCADE 决定 |

没有发现 SQLAlchemy 先清空关联行、从而绕过分类 RESTRICT 的配置。

### 8.3 循环导入

模型集中在单一 `app.models` 模块，Python 3.14 的延迟注解求值可以解析后置定义的 Device 类。静态导入和 mapper 配置均成功，没有循环导入错误。

## 9. downgrade 完整性

### 9.1 建表与删表

upgrade：

1. `device_category`
2. `device`
3. `device_category_link`

downgrade：

1. `device_category_link`
2. `device`
3. `device_category`

顺序满足外键依赖。

### 9.2 索引

upgrade 创建 5 个索引，downgrade 删除相同的 5 个索引：

- `ix_device_category_name`
- `ix_device_device_code`
- `ix_device_responsible_user_id`
- `ix_device_status`
- `ix_device_category_link_category_id`

### 9.3 约束

PK、FK、CHECK 随表删除自动移除，无需单独 drop。downgrade 不需要数据回填，因为新迁移只新增空表，没有修改现有 User/Item 数据。

结论：downgrade 完整。

## 10. 是否允许进入数据库迁移阶段

### 10.1 代码与迁移文件层面

**允许进入。**

理由：

- 单一 head 且父 revision 正确。
- user 主键类型与负责人外键类型匹配。
- metadata 与迁移表结构一致。
- 删除策略、索引、CHECK、默认值均符合已确认规则。
- ORM 映射与 downgrade 完整。
- 没有发现必须修改迁移草案才能继续的 High/Critical 缺陷。

### 10.2 实际执行前条件

以下条件属于环境或后续业务实现，不是当前迁移草案的代码缺陷：

1. 确认目标数据库实际处于 `fe56fa70289e` 或可安全到达该版本。
2. 确保新迁移文件已被纳入发布物和版本控制。
3. 在隔离数据库执行 upgrade/downgrade 验证。
4. 后续设备 CRUD 必须实现负责人 active 校验。
5. 后续设备查询必须使用统一编号规范化函数。
6. 若系统存在绕过 ORM 的写入，需要先确认 timestamp server default/trigger 策略。

## 11. 尚未验证的运行时风险

本次审计没有验证：

- 目标数据库实际 `alembic_version`。
- 生产或测试数据库的真实 schema 是否与迁移历史一致。
- `alembic upgrade` 是否能在真实 PostgreSQL 上成功执行。
- `alembic downgrade` 是否能在真实 PostgreSQL 上成功执行。
- CHECK、FK、唯一索引在真实数据库中的创建结果。
- User 删除时真实 `ON DELETE SET NULL` 行为。
- Device 删除时真实 `ON DELETE CASCADE` 行为。
- Category 被引用时真实 `ON DELETE RESTRICT` 行为。
- ORM 删除 Category 时 `passive_deletes="all"` 的实际行为。
- 并发创建设备编号时的唯一冲突与 API 错误映射。
- 批量/原始 SQL 写入 timestamp 的行为。
- 设备 CRUD/API 的负责人 `is_active=True` 校验。
- 设备编号查询规范化路径。
- pytest、Docker、CI 或集成测试。

## 12. 审计方法与证据

本次使用只读静态检查：

- AST 解析 revision 链，确认唯一 head 和 down_revision。
- AST 解析新迁移的建表、索引、外键和 downgrade 操作。
- 导入 SQLModel metadata，逐字段比较类型、nullable、默认值、PK、FK、CHECK 和索引。
- `configure_mappers()` 和 SQLAlchemy inspect 检查关系、back_populates、cascade、passive_deletes。
- 内存 Pydantic 契约检查设备编号规范化和空值拒绝。
- Ruff 检查模型和迁移文件。
- `git diff --check` 和尾随空白检查。

未连接数据库，未执行 Alembic upgrade/downgrade，未执行数据库写入。
