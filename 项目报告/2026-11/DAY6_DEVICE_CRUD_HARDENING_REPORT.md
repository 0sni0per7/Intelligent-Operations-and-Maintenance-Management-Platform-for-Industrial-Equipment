# Day 6 Phase 2B：CRUD 事务加固报告

> 实施日期：2026-11-13
>
> 范围：F-01 统一异常回滚、F-02 DML 后回滚测试、F-03 负责人更新测试。
>
> 结果：Device CRUD 测试 29 passed；完整隔离测试 89 passed。
>
> 本阶段没有修改模型、Alembic migration、API、权限、前端、Docker、Compose 或 CI。

## 1. 修改文件

| 状态 | 文件 | 修改内容 |
|---|---|---|
| 修改 | `backend/app/crud.py` | F-01：四类写操作统一 rollback |
| 修改 | `backend/tests/crud/test_device.py` | 新增 F-01/F-02/F-03 回归测试 |
| 修改 | `backend/tests/utils/device.py` | 测试工具支持显式设备名称 |
| 新增 | `DAY6_DEVICE_CRUD_HARDENING_REPORT.md` | 本报告 |

没有修改：

- `backend/app/models.py`
- `backend/app/alembic/versions/`
- API 路由和依赖
- 前端
- Docker/Compose/CI

## 2. F-01：统一异常回滚

### 2.1 delete_device

位置：`backend/app/crud.py:294-303`

实现：

- IntegrityError：保留原有 rollback 后重新抛出。
- 其他 Exception：新增 rollback 后重新抛出原始异常。
- Device 删除仍只执行一次 `session.delete()` 和一次 commit。
- 分类关联仍由数据库 CASCADE 清理。

### 2.2 create_device_category

位置：`backend/app/crud.py:378-392`

实现：

- add、commit、refresh 放入同一异常处理范围。
- IntegrityError：rollback 后重新抛出。
- 其他 Exception：rollback 后重新抛出。
- 未增加额外 commit。

### 2.3 update_device_category

位置：`backend/app/crud.py:395-413`

实现：

- sqlmodel_update、add、commit、refresh 放入同一异常处理范围。
- IntegrityError：rollback 后重新抛出。
- 其他 Exception：rollback 后重新抛出。
- 未增加额外 commit。

### 2.4 delete_device_category

位置：`backend/app/crud.py:425-442`

实现：

- `_count_category_links()` 引用查询移入 try 块。
- 引用存在时抛出的 `DeviceCategoryInUse` 会进入通用 Exception 路径，rollback 后原样重新抛出。
- 引用数量查询本身出现非 IntegrityError 时，同样 rollback 后重新抛出。
- FK RESTRICT 的 IntegrityError 仍转换为 `DeviceCategoryInUse`。
- 其他 IntegrityError 和 Exception 均不会被吞掉。

### 2.5 未修改的方法

`create_device` 和 `update_device` 已有完整的 IntegrityError 与通用 Exception rollback，本阶段没有修改。

## 3. F-02：真正的 DML 后回滚测试

测试：

- `test_failed_update_after_dml_rolls_back_device_and_links`
- 位置：`backend/tests/crud/test_device.py:235`

### 3.1 如何确保异常发生在 DML 之后

测试使用 `install_failing_commit_after_flush()`：

```python
def fail_commit() -> None:
    db.flush()
    raise RuntimeError("forced commit failure")
```

执行顺序：

1. 创建 Device，并关联原分类。
2. 准备另一个替换分类。
3. 调用 `update_device()` 同时修改设备名称和分类集合。
4. `update_device()` 修改 ORM Device 字段。
5. `_replace_device_categories()` 执行 Link 的 DELETE，并添加新 Link。
6. 测试替换 Session.commit 为 failing commit。
7. failing commit 先执行 `db.flush()`，实际发出 Device UPDATE 和 Link INSERT/DELETE SQL。
8. flush 成功后立即抛出 RuntimeError。
9. `update_device()` 捕获通用 Exception，执行 rollback 后原样重新抛出。
10. 测试重新查询数据库。

断言：

- Device 名称仍为原值。
- 原分类关联仍存在。
- 替换分类没有成为当前关联。

因此测试证明的是 DML 已执行后的回滚，而不是原有测试中“分类预校验失败”的路径。

## 4. F-01 异常路径测试

新增以下测试，均通过真实 PostgreSQL Session：

| 测试 | 位置 | 验证 |
|---|---|---|
| `test_delete_device_rolls_back_unexpected_error` | `backend/tests/crud/test_device.py:280` | DELETE flush 后发生非 IntegrityError，Device 和 Link 恢复 |
| `test_create_device_category_rolls_back_unexpected_error` | `backend/tests/crud/test_device.py:333` | INSERT flush 后失败，分类数量不变 |
| `test_update_device_category_rolls_back_unexpected_error` | `backend/tests/crud/test_device.py:372` | UPDATE flush 后失败，分类名称恢复 |
| `test_delete_device_category_rolls_back_unexpected_error` | `backend/tests/crud/test_device.py:395` | DELETE flush 后失败，分类重新可查 |

所有 failing commit 都先调用 `db.flush()`，确保异常发生在真实 DML 之后。

## 5. F-03：负责人更新测试

新增：

| 测试 | 位置 | 验证 |
|---|---|---|
| `test_update_responsible_user_to_active_user` | `backend/tests/crud/test_device.py:469` | 可设置为存在且 active 的 User |
| `test_update_responsible_user_to_inactive_user_rolls_back_fields` | `backend/tests/crud/test_device.py:482` | inactive User 抛 `ResponsibleUserUnavailable`；设备名称、负责人和分类不产生部分修改 |
| `test_update_responsible_user_to_none` | `backend/tests/crud/test_device.py:519` | 显式 null 可解除负责人 |

## 6. F-04：查询次数测试

未新增查询次数测试。

原因：

- 需要依赖 SQLAlchemy event 监听和固定 SQL 次数。
- `selectinload` 可能受 Session identity map、批量加载策略、SQLAlchemy 版本和测试数据状态影响。
- 对“精确执行 N 条 SQL”的断言容易变成脆弱测试。
- 当前实现已通过代码审查确认 `get_device`、`get_device_by_code` 和 `list_devices` 均使用 selectinload。

该测试留待后续需要做性能回归时，使用稳定的查询计数工具单独实现。

## 7. TDD RED 结果

在修复 F-01 前先增加测试，执行：

```text
uv run pytest tests/crud/test_device.py -q
```

结果：

```text
4 failed, 25 passed
```

失败项：

- `test_delete_device_rolls_back_unexpected_error`
- `test_create_device_category_rolls_back_unexpected_error`
- `test_update_device_category_rolls_back_unexpected_error`
- `test_delete_device_category_rolls_back_unexpected_error`

失败均因旧实现没有在这些方法中处理非 IntegrityError rollback，符合预期。

## 8. 修复后测试结果

### 8.1 Device CRUD 测试

命令：

```text
uv run pytest tests/crud/test_device.py -q
```

结果：

```text
29 passed, 4 warnings in 2.22s
```

### 8.2 完整隔离测试

命令：

```text
uv run python scripts/run_isolated_tests.py
```

结果：

```text
89 passed, 87 warnings in 12.55s
```

总覆盖率：

```text
92%
```

`app/crud.py` 覆盖率：

```text
93%
```

警告为现有 TestClient 弃用、默认配置弱密钥、短 JWT key 和前端目录缺失提示，不影响测试结果。

## 9. 静态检查

目标文件 Ruff：

```text
All checks passed!
```

目标文件格式：

```text
3 files left unchanged
```

Mypy：

```text
Success: no issues found in 3 source files
```

## 10. 未解决问题和风险

| 风险 | 说明 | 后续建议 |
|---|---|---|
| 分类名称唯一冲突 | `create_device_category` / `update_device_category` 仍将 IntegrityError 原样抛出 | API 阶段映射为明确 409 |
| 无 N+1 查询数测试 | 本次因稳定性原因未增加 | 后续使用稳定的查询计数工具补充 |
| 通用 rollback 会结束当前 Session 事务 | CRUD 假定自己拥有事务边界 | 若未来嵌入更大事务，应改为统一 Unit of Work |
| 没有 API 层 | 业务异常尚未映射 HTTP 状态 | 下一阶段实现 |

F-01、F-02 和 F-03 已完成。

## 11. 范围合规

- 没有修改 `backend/app/models.py`。
- 没有修改 Alembic migration。
- 没有修改 API 路由、权限依赖或前端。
- 没有修改 Docker、Compose 或 CI。
- 没有删除文件或数据库数据。
- 没有执行 Git add、commit、push、reset 或 clean。
- 没有输出环境变量中的真实密码或密钥。

本阶段停止，等待人工审核。
