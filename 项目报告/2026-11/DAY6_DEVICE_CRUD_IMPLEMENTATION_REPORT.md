# Day 6 Phase 2A：设备管理 CRUD 核心逻辑实施报告

> 实施日期：2026-11-13
>
> 阶段范围：Device 和 DeviceCategory CRUD 核心数据操作、业务异常、测试工具和 CRUD 测试。
>
> 当前状态：代码完成，静态检查和 pytest collection 通过；真实 PostgreSQL fixture 测试因隔离测试数据库端口未开放而未执行。
>
> 本阶段没有实现 API 路由、权限依赖、前端、Alembic migration 或其他业务模块。

## 1. 修改和新增的文件

| 状态 | 文件 | 说明 |
|---|---|---|
| 修改 | `backend/app/crud.py` | 增加 Device/DeviceCategory CRUD、事务、过滤、预加载和 IntegrityError 转换 |
| 新增 | `backend/app/errors.py` | 增加四类 Device CRUD 业务异常 |
| 新增 | `backend/tests/crud/test_device.py` | 21 个 Device/Category CRUD 测试 |
| 新增 | `backend/tests/utils/device.py` | 随机 Device/Category 测试工具 |
| 新增 | `DAY6_DEVICE_CRUD_IMPLEMENTATION_REPORT.md` | 本实施报告 |

没有修改：

- `backend/app/models.py`
- Alembic migration
- API 路由
- 权限依赖
- 前端
- Docker/Compose/CI
- 现有 User 和 Item 业务逻辑

## 2. CRUD 方法实现

### 2.1 Device 查询

| 方法 | 位置 | 功能 |
|---|---|---|
| `get_device` | `backend/app/crud.py:111` | 按 UUID 查询 Device，并预加载分类 |
| `get_device_by_code` | `backend/app/crud.py:118` | 查询前执行 `normalize_device_code()`；支持更新时排除自身 |
| `get_active_responsible_user` | `backend/app/crud.py:133` | 查询存在且 `is_active=True` 的 User；使用 `FOR UPDATE` 锁定用户行 |
| `list_devices` | `backend/app/crud.py:303` | 分页、状态/分类/负责人/编号过滤，预加载分类并返回 `(list, count)` |

分类预加载使用：

```python
DEVICE_CATEGORIES_LOAD = selectinload(cast(Any, Device.categories))
```

`cast` 是因为 SQLModel 在静态类型上将 relationship 暴露为 `list[DeviceCategory]`，而 SQLAlchemy loader 类型要求 `QueryableAttribute`。运行时仍使用真实 relationship loader，并已通过导入检查。

### 2.2 Device 写操作

| 方法 | 位置 | 功能 |
|---|---|---|
| `create_device` | `backend/app/crud.py:192` | 规范化编号、检查重复、校验负责人和分类、创建设备与 Link，单次 commit |
| `update_device` | `backend/app/crud.py:234` | 局部更新字段、负责人变更、分类保留/清空/替换，单次 commit |
| `delete_device` | `backend/app/crud.py:294` | 删除 Device，由 DB CASCADE 清理 Link |

### 2.3 DeviceCategory CRUD

| 方法 | 位置 | 功能 |
|---|---|---|
| `get_device_category` | `backend/app/crud.py:351` | 按 UUID 查询分类 |
| `list_device_categories` | `backend/app/crud.py:357` | 分类分页和总数 |
| `create_device_category` | `backend/app/crud.py:375` | 创建分类 |
| `update_device_category` | `backend/app/crud.py:389` | 局部更新分类 |
| `delete_device_category` | `backend/app/crud.py:416` | 删除分类；引用检查 + FK RESTRICT 并发兜底 |

## 3. 分类关系和更新语义

### 3.1 创建

`create_device` 的处理顺序：

1. 规范化设备编号。
2. 预先检查规范化编号是否已存在。
3. 如果指定负责人，在数据库事务中查询 active User。
4. 批量查询所有分类并找出缺失 ID。
5. 创建 Device 并 `flush()` 获取 UUID。
6. 创建所有 `DeviceCategoryLink`。
7. 一次 commit。
8. 重新查询带 categories 的 Device 返回。

任何一步失败都 rollback，Device 和 Link 不会留下半成品。

### 3.2 更新

`update_device` 使用 `DeviceUpdate.model_dump(exclude_unset=True)` 区分未传字段：

- 未传 `category_ids`：不执行 Link 修改。
- `category_ids=[]`：删除该 Device 的全部 Link。
- 非空 `category_ids`：删除旧 Link 后创建新 Link。

分类修改使用同一次 Session commit。Device 字段修改和 Link 替换在同一事务中完成。

### 3.3 删除

- `delete_device` 只删除 Device。
- `device_category_link.device_id` 的数据库 FK 为 CASCADE，因此 Link 自动清理。
- DeviceCategory 不删除。
- `delete_device_category` 先查询 Link 数量；有引用时抛 `DeviceCategoryInUse`。
- 如果预检查后发生并发关联，数据库 FK RESTRICT 会产生 `IntegrityError`，CRUD 捕获后同样转换为 `DeviceCategoryInUse`。

## 4. 事务与异常处理

### 4.1 业务异常

`backend/app/errors.py` 定义：

| 异常 | 用途 |
|---|---|
| `DeviceCodeConflict` | 设备编号冲突 |
| `ResponsibleUserUnavailable` | 负责人不存在或未启用 |
| `DeviceCategoriesNotFound` | 一个或多个分类 ID 不存在 |
| `DeviceCategoryInUse` | 分类仍被设备引用 |

CRUD 没有导入或抛出 FastAPI `HTTPException`。

### 4.2 IntegrityError

使用 PostgreSQL 的 constraint name 识别具体冲突，并提供原始异常文本兜底：

```python
DEVICE_CODE_UNIQUE_INDEX = "ix_device_device_code"
DEVICE_CATEGORY_FK = "fk_dcl_category_id_category"
```

处理规则：

- `ix_device_device_code` -> `DeviceCodeConflict`
- `fk_dcl_category_id_category` -> `DeviceCategoriesNotFound` 或 `DeviceCategoryInUse`
- 其他 IntegrityError：rollback 后重新抛出

因此设备编号不仅依赖事前查询，也覆盖并发插入的数据库唯一约束。

### 4.3 Rollback

- `create_device`：业务异常和 IntegrityError 均 rollback。
- `update_device`：校验失败、Link 替换失败和 commit 失败均 rollback。
- `delete_device`：IntegrityError 时 rollback。
- `create_device_category` / `update_device_category`：IntegrityError 时 rollback。
- `delete_device_category`：并发 FK 冲突时 rollback。

## 5. 筛选与计数

`list_devices` 支持：

- `status`
- `category_id`
- `responsible_user_id`
- `device_code`
- `skip`
- `limit`

编号筛选在查询前执行规范化。

分类筛选通过 `device_category_link` join：

- 数据查询使用 `distinct()` 避免重复 Device。
- count 使用 `count(distinct Device.id)`。
- 所有查询使用 selectinload 预加载分类，避免列表 N+1。

## 6. 测试覆盖

新增 `backend/tests/crud/test_device.py`，当前收集到 21 个测试。

覆盖以下要求：

| 要求 | 测试 |
|---|---|
| 编号去空格并大写 | `test_create_device_normalizes_code` |
| 更新编号规范化 | `test_update_device_normalizes_code` |
| 重复编号创建失败 | `test_duplicate_device_code_raises` |
| 并发唯一冲突转换 | `test_device_code_integrity_error_maps_to_conflict` |
| 负责人不存在 | `test_missing_responsible_user_raises` |
| 负责人未启用 | `test_inactive_responsible_user_raises` |
| 多分类 | `test_device_can_have_multiple_categories` |
| 分类不存在 | `test_missing_category_raises_and_does_not_create_device` |
| 按编号规范化查询 | `test_get_device_by_code_normalizes_query` |
| 查询预加载分类 | `test_get_device_returns_categories` |
| 未传分类保持不变 | `test_update_device_without_category_ids_preserves_categories` |
| 空数组清空分类 | `test_update_device_with_empty_category_ids_clears_categories` |
| 新列表替换分类 | `test_update_device_replaces_categories` |
| 分类更新失败不产生部分修改 | `test_failed_category_update_rolls_back_device_changes` |
| 删除 Device 清理 Link | `test_delete_device_removes_links_and_keeps_categories` |
| 删除引用分类失败 | `test_delete_referenced_category_raises` |
| 并发分类删除冲突转换 | `test_concurrent_category_delete_integrity_error_maps_to_in_use` |
| 删除未引用分类 | `test_delete_unreferenced_category_succeeds` |
| 分类查询和更新 | `test_update_device_category` |
| 分类列表分页 | `test_list_device_categories_supports_pagination` |
| Device 过滤和分页 | `test_list_devices_supports_filters_and_pagination` |

测试工具位于 `backend/tests/utils/device.py`：

- `random_device_code`
- `create_random_device_category`
- `create_random_device`

## 7. 实际执行的检查

### 7.1 TDD RED

在实现前执行：

```text
python -c "import tests.crud.test_device"
```

结果：

```text
ModuleNotFoundError: No module named 'app.errors'
```

失败原因符合预期：业务异常和 CRUD 尚未实现。

### 7.2 Ruff

目标文件检查：

```text
ruff check --config backend/pyproject.toml \
  backend/app/errors.py \
  backend/app/crud.py \
  backend/tests/crud/test_device.py \
  backend/tests/utils/device.py
```

结果：

```text
All checks passed!
```

格式检查：

```text
ruff format --check ...
```

结果：

```text
4 files already formatted
```

### 7.3 Mypy

命令：

```text
mypy app/errors.py app/crud.py tests/crud/test_device.py tests/utils/device.py
```

结果：

```text
Success: no issues found in 4 source files
```

### 7.4 Python 编译

```text
python -m compileall -q app/errors.py app/crud.py \
  tests/crud/test_device.py tests/utils/device.py
```

结果：exit code 0。

### 7.5 Pytest collection

Device 测试：

```text
pytest --collect-only -q tests/crud/test_device.py
```

结果：

```text
21 tests collected
```

全部测试：

```text
pytest --collect-only -q tests/
```

结果：

```text
81 tests collected
```

collection 不执行 fixture，也没有连接数据库。

### 7.6 Git 空白检查

```text
git diff --check
```

结果：无输出，exit code 0。

### 7.7 全后端 Ruff 的非阻断结果

执行：

```text
ruff check --config backend/pyproject.toml backend/app backend/tests
```

结果：发现 10 个既有测试文件的 `I001` 导入排序问题。这些文件不是本阶段修改文件，目标文件和新增文件本身均通过 Ruff。

未对既有文件进行批量格式化，以避免扩大范围并覆盖用户改动。

## 8. 数据库测试阻塞

### 8.1 环境检查

- `127.0.0.1:5433` 端口检查结果为关闭。
- Docker CLI 返回无法连接 Docker daemon 的权限错误。

因此没有启动测试容器，也没有连接开发数据库或测试数据库。

### 8.2 未执行的真实测试

以下测试尚未在 PostgreSQL 上执行：

- 全部 21 个 Device CRUD fixture 测试。
- 唯一约束冲突的数据库实际执行。
- active User 的 `FOR UPDATE` 行为。
- commit/rollback 和 savepoint 行为。
- CASCADE、RESTRICT 实际外键行为。
- 分类过滤 SQL 和 count distinct。
- selectinload 的实际查询次数。

### 8.3 恢复测试所需环境

需要在隔离测试数据库启动且迁移到当前 head 后执行。测试数据库启动命令由项目配置提供：

```text
docker compose --env-file backend/.env.test -f compose.test.yml up -d --wait db-test
```

数据库就绪后，可使用项目现有隔离测试入口：

```text
cd backend
bash scripts/test.sh device-crud
```

该入口会针对 `app_test` 执行迁移、全量测试和 coverage。也可以在与项目一致的隔离环境变量下单独执行：

```text
cd backend
python -m pytest tests/crud/test_device.py
```

本报告不包含 `.env.test` 或任何凭据值。

## 9. 未完成事项和风险

| 类型 | 说明 |
|---|---|
| 未完成 | PostgreSQL 上的 Device CRUD 测试尚未执行 |
| 未完成 | 本阶段按范围没有 API 路由和权限依赖 |
| 未完成 | 业务异常到 HTTP 409/422 的映射将在 API 阶段实现 |
| 风险 | `IntegrityError` 映射依赖迁移中的约束名称，代码已有文本兜底，但仍需真实数据库测试确认 |
| 风险 | 分类名称唯一冲突目前保留为原始 IntegrityError，因为本阶段没有定义分类名称冲突业务异常；API 阶段需要映射为明确 409 |
| 风险 | `skip`/`limit` CRUD 层不做范围校验，应由 API 层使用 Query 约束 |
| 风险 | 测试 savepoint 回滚行为未在真实 PostgreSQL fixture 中验证 |
| 风险 | 全后端 Ruff 仍有既有测试导入排序问题，不属于本次改动 |

## 10. 范围合规

- 未修改 `backend/app/models.py`。
- 未创建或修改 Alembic migration。
- 未修改 API 路由或权限依赖。
- 未修改前端、Docker、Compose 或 CI。
- 未启动或清理容器、卷或数据。
- 未连接开发数据库。
- 未执行数据库写入或迁移。
- 未执行 Git add、commit、push、reset 或 clean。
- 没有输出 `.env` 或 `.env.test` 中的真实凭据。

本阶段停止，等待人工审核。
