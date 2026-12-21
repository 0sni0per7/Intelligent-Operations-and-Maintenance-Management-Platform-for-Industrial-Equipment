# Day 6 剩余问题修复报告

> 实施日期：2026-11-13
>
> 范围：分类名称唯一冲突、测试环境密钥加固、多分类筛选去重测试。
>
> 结果：专项测试 37 passed；完整隔离测试 97 passed，总覆盖率 92%。

## 1. 修改文件

| 状态 | 文件 | 说明 |
|---|---|---|
| 修改 | `backend/app/errors.py` | 新增 `DeviceCategoryNameConflict` |
| 修改 | `backend/app/crud.py` | 分类名称唯一约束精确识别与领域异常转换 |
| 修改 | `backend/tests/conftest.py` | direct pytest 测试密钥和超级用户密码加固 |
| 修改 | `backend/scripts/run_isolated_tests.py` | isolated runner 子进程测试配置加固 |
| 修改 | `backend/tests/crud/test_device.py` | 分类冲突、非目标 IntegrityError、多分类筛选测试 |
| 新增 | `backend/tests/test_test_environment_security.py` | 测试环境安全配置检查 |
| 新增 | `DAY6_REMAINING_ISSUES_FIX_REPORT.md` | 本报告 |

没有修改：

- `backend/app/models.py`
- Alembic migration
- API 路由或权限依赖
- 前端
- Docker、Compose、CI

## 2. 分类名称唯一冲突

### 2.1 领域异常

新增：

```python
class DeviceCategoryNameConflict(DeviceCRUDError)
```

位置：`backend/app/errors.py:33-36`

异常保存冲突名称，并提供领域错误消息。

### 2.2 约束识别

新增常量：

```python
DEVICE_CATEGORY_NAME_UNIQUE_INDEX = "ix_device_category_name"
```

位置：`backend/app/crud.py:35`

创建和更新只使用 PostgreSQL 异常的 `diag.constraint_name` 精确识别该唯一索引，不使用宽泛异常文本匹配。

### 2.3 create_device_category

位置：`backend/app/crud.py:380-397`

处理：

1. 执行 add、commit、refresh。
2. IntegrityError 时先 rollback。
3. constraint name 等于 `ix_device_category_name` 时转换为 `DeviceCategoryNameConflict`。
4. 其他 IntegrityError rollback 后原样重新抛出。
5. 其他 Exception rollback 后原样重新抛出。

### 2.4 update_device_category

位置：`backend/app/crud.py:399-424`

处理：

1. 执行 sqlmodel_update、add、commit、refresh。
2. IntegrityError 时 rollback。
3. 仅当本次显式更新了 `name` 且 constraint name 为分类名称唯一索引时转换异常。
4. 保留当前名称但只修改 description 时不会误触发名称冲突转换。
5. 其他 IntegrityError 和 Exception 保持原有处理方式。

### 2.5 名称首尾空格

现有 Schema 已执行名称规范化：

- `DeviceCategoryBase.normalize_name`：`backend/app/models.py:141-146`
- `DeviceCategoryUpdate.normalize_name`：`backend/app/models.py:209-214`

因此新增了规范化后的重复名称测试，没有引入新的业务规则。

## 3. 测试环境密钥加固

### 3.1 direct pytest

位置：`backend/tests/conftest.py:22-23`、`backend/tests/conftest.py:77-91`

在导入 `app.core.config` 之前：

- 若 SECRET_KEY 缺失、为默认占位值或不足 32 字节，生成 `secrets.token_urlsafe(32)`。
- 若超级用户密码缺失、为默认占位值或不足 16 字节，生成随机临时密码。
- 使用 `os.environ` 覆盖，确保 Pydantic Settings 在后续导入时读取测试值。

### 3.2 isolated runner

位置：`backend/scripts/run_isolated_tests.py:71-77`、`backend/scripts/run_isolated_tests.py:88`

新增 `build_test_environment()`：

- 复制父进程环境。
- 设置隔离测试数据库 URL。
- 生成至少 32 字节 SECRET_KEY。
- 生成非默认临时超级用户密码。
- 将同一环境传给 migration、pytest 和 coverage 子进程。

### 3.3 安全性

- 不将生成值写入仓库。
- 不记录生成值。
- 不修改 `backend/app/core/config.py` 的生产校验规则。
- 不修改 `.env`、`.env.test` 或任何真实凭据。
- direct pytest 和 isolated runner 两条路径均覆盖。

## 4. 多分类筛选测试

新增：

```text
test_list_devices_category_filter_deduplicates_multi_category_device
```

位置：`backend/tests/crud/test_device.py:559`

测试构造：

1. 两个分类。
2. 一个 Device 同时关联这两个分类。
3. 分别按两个分类过滤。
4. 每个结果只包含该 Device 一次。
5. 两次 count 均为 1。

CRUD 的 `distinct()` 和 `count(distinct Device.id)` 无需修改。

## 5. 新增测试

### 5.1 分类名称冲突

- `test_create_duplicate_device_category_name_raises`
- `test_create_normalized_duplicate_device_category_name_raises`
- `test_update_device_category_to_existing_name_raises_and_preserves_name`
- `test_update_device_category_keeping_current_name_succeeds`
- `test_unrelated_integrity_error_is_not_category_name_conflict`

非目标 IntegrityError 测试使用 `constraint_name="some_other_constraint"` 的合成异常，确认不会被转换为分类名称冲突。

### 5.2 测试环境安全

`backend/tests/test_test_environment_security.py`：

- `test_direct_pytest_uses_non_default_test_secrets`
- `test_isolated_runner_builds_child_environment_with_test_secrets`

断言：

- SECRET_KEY 不是默认占位值。
- SECRET_KEY 至少 32 字节。
- FIRST_SUPERUSER_PASSWORD 不是默认占位值。
- 密码至少 16 字节。
- isolated runner 构造的子进程环境包含安全测试配置。

### 5.3 多分类筛选

- `test_list_devices_category_filter_deduplicates_multi_category_device`

## 6. 测试结果

### 6.1 TDD RED

实现前运行：

```text
uv run pytest tests/crud/test_device.py tests/test_test_environment_security.py -q
```

结果：2 个 collection error。

原因：

- 缺少 `DeviceCategoryNameConflict`。
- 缺少 `build_test_environment`。

符合新增测试先失败的要求。

### 6.2 专项测试

命令：

```text
uv run pytest tests/crud/test_device.py tests/test_test_environment_security.py -q
```

结果：

```text
37 passed, 2 warnings in 2.89s
```

配置弱密钥和默认密码警告已经消失。剩余 2 个 warning 为：

- FastAPI TestClient 的 Starlette/httpx 弃用提示。
- 后端目录内不存在 `app/frontend` 的启动提示。

### 6.3 完整隔离测试

命令：

```text
uv run python scripts/run_isolated_tests.py
```

结果：

```text
97 passed, 2 warnings in 13.92s
```

总覆盖率：92%

`app/crud.py` 覆盖率：95%

`app/errors.py` 覆盖率：100%

## 7. 静态检查

Ruff：

```text
All checks passed!
```

格式：

```text
6 files left unchanged
```

Mypy：

```text
Success: no issues found in 6 source files
```

Mypy 使用：

```text
--explicit-package-bases
```

原因是 `backend/scripts` 不是独立 package，直接同时检查 `scripts/run_isolated_tests.py` 和 `tests/...` 会触发模块名重复。

## 8. 未解决问题和风险

| 项目 | 状态 |
|---|---|
| 分类名称冲突领域异常 | 已解决 |
| 分类名称冲突 API 409 映射 | 留到 API 阶段 |
| 测试弱密钥/default password warning | 已解决 |
| 多分类 count 去重测试 | 已补充 |
| selectinload 查询次数测试 | 未在本次范围 |
| commit 后 refresh 边缘语义 | 未在本次范围，保持现有行为 |
| 多写 Service 的事务所有权 | 未在本次范围，当前单 CRUD 调用边界不变 |

没有发现需要修改模型、迁移、API 或数据库结构才能完成本任务的事项。

## 9. 开发数据库隔离确认

- isolated runner 输出目标为 `127.0.0.1:5433` 的 `app_test`。
- 测试 fixture 会再次校验实际连接的数据库名称。
- 测试事务由 fixture 外层 rollback 清理。
- 未连接开发数据库。
- 未删除或重建 Docker 数据卷。
- 未修改真实环境凭据。

## 10. 范围合规

- 未修改模型或迁移。
- 未修改 API、权限、前端、Docker、Compose 或 CI。
- 未执行 Git 写操作。
- 未删除文件或数据库数据。
- 未输出真实密码、Token 或环境变量敏感值。

本阶段停止，等待人工审核。
