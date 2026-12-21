# Day 6 Phase 2A：Device CRUD 最终代码审查

> 审查日期：2026-11-13
>
> 审查性质：只读源代码与测试审查。
>
> 审查范围：`backend/app/crud.py`、`backend/app/errors.py`、Device/Category 模型与迁移约束、`backend/tests/crud/test_device.py`、测试工具和 Session fixture。
>
> 按要求，本次没有修改任何代码或测试，没有执行 Git 操作，也没有重复运行已经通过的测试。以下结论基于当前源代码和测试源码。

## 1. 审查结论

当前 Device 和 DeviceCategory CRUD 实现通过核心功能审查。

- Device 与分类关联的创建位于同一事务。
- Device 字段更新和分类替换位于同一事务。
- `category_ids` 的未传、空数组、非空数组三种语义正确。
- 设备编号在创建、更新、查询和筛选中执行统一规范化。
- 负责人存在性和 active 状态检查正确，`FOR UPDATE` 使用合理。
- Device 删除依赖数据库 CASCADE。
- Category 删除使用预检查加数据库 RESTRICT 并发兜底。
- 分类筛选使用 `distinct` 和 `count(distinct)`，不会重复返回或重复计数。
- Device 查询使用 `selectinload` 预加载分类。
- F-01 的统一异常 rollback 已完成。
- F-02 的 DML 后回滚测试已存在，确实在 flush 后注入异常。
- F-03 的负责人 active、inactive 和 null 更新测试已存在。

本次未发现 Critical、High 或必须在 API 开发前修复的功能缺陷。

## 2. 发现的问题

| 编号 | 严重程度 | 问题 | 影响 | 是否需要修改 |
|---|---|---|---|---|
| F-01 | Low | 分类 create/update 的 `refresh` 位于 commit 之后 | 如果 commit 已成功但 refresh 失败，rollback 只能恢复 Session 状态，无法撤销已提交数据 | 可选，后续评估 |
| F-02 | Low | 非 IntegrityError 测试通过 `flush` 后抛 RuntimeError 模拟 | 能验证 CRUD rollback 控制流，但不能模拟真实 DBAPI 连接中断后的 Session 状态 | 可选，后续可增加 |
| F-03 | Low | 分类名称唯一冲突仍以原始 IntegrityError 抛出 | API 阶段若未转换会形成 500 | API 阶段必须映射 |
| F-04 | Low | 没有 selectinload 查询次数测试 | 当前代码正确，但未来可能回归为 N+1 | 可选 |
| F-05 | Low | 没有专门测试“多分类设备按一个分类过滤”的 count distinct | 当前 SQL 已使用 distinct，逻辑正确 | 可选 |

已修复的原审查问题：

- F-01 四个写操作缺少非 IntegrityError rollback：已修复。
- F-02 原先的回滚测试只覆盖预校验失败：已新增 DML 后失败测试。
- F-03 负责人更新分支缺少测试：已新增三项测试。

## 3. 逐项审查

### 3.1 create_device：事务和回滚

**检查位置**

- `backend/app/crud.py:192-231`
- `backend/app/crud.py:142-165`

**审查结论：通过**

**具体原因**

1. 创建前规范化设备编号并预检查唯一性。
2. 指定负责人时查询 active User。
3. 批量查询全部 Category 并检查缺失 ID。
4. 创建 Device 后只执行 `flush()`，没有提前 commit。
5. 同一事务中添加全部 `DeviceCategoryLink`。
6. 最后执行一次 commit。
7. IntegrityError 与所有其他 Exception 均 rollback 后重新抛出。
8. 分类缺失、负责人不可用和编号冲突均在持久化前失败。

**是否需要修改：否**

创建设备和分类关联处于同一事务。

### 3.2 update_device：三种 category_ids 语义和原子性

**检查位置**

- `backend/app/crud.py:234-291`
- `backend/app/models.py:314-349`
- `backend/tests/crud/test_device.py:161-264`

**审查结论：通过**

**具体原因**

- `model_dump(exclude_unset=True)` 保留字段是否被显式传入。
- 未传 `category_ids` 时没有该 key，不对 Link 做任何操作。
- 显式传 `[]` 时 key 存在，`_replace_device_categories()` 删除全部旧 Link。
- 非空数组时删除旧 Link 并添加新 Link，形成整体替换。
- Device 字段修改和 Link 修改位于同一事务，只 commit 一次。
- 分类存在性在修改 Device 前验证。
- IntegrityError 和通用 Exception 均 rollback 后重新抛出。

**是否需要修改：否**

三种输入语义均正确，原子更新逻辑完整。

### 3.3 设备编号规范化和唯一冲突

**检查位置**

- `backend/app/models.py:239-244`
- `backend/app/models.py:327-332`
- `backend/app/crud.py:118-130`
- `backend/app/crud.py:192-231`
- `backend/app/crud.py:246-255`
- `backend/app/crud.py:321-322`
- `backend/tests/crud/test_device.py:56-79`
- `backend/tests/crud/test_device.py:129-158`
- `backend/tests/crud/test_device.py:421-466`

**审查结论：通过**

**具体原因**

- 创建输入在 Schema 层规范化，CRUD 创建入口再次规范化。
- 更新输入在 Schema 层规范化，CRUD 更新入口再次规范化。
- 按编号查询前执行 `normalize_device_code()`。
- 列表按编号筛选前执行相同规范化。
- 更新唯一性检查排除当前 Device。
- 预检查无法覆盖并发，最终由 `ix_device_device_code` 唯一索引兜底。
- IntegrityError 通过 constraint name 识别并转换为 `DeviceCodeConflict`，并提供异常文本兜底。

测试通过 monkeypatch 绕过预检查并触发真实数据库唯一冲突，验证了并发兜底转换。

**是否需要修改：否**

### 3.4 负责人存在性、active 状态和 FOR UPDATE

**检查位置**

- `backend/app/crud.py:133-139`
- `backend/app/crud.py:198-204`
- `backend/app/crud.py:257-266`
- `backend/tests/crud/test_device.py:82-98`
- `backend/tests/crud/test_device.py:469-532`

**审查结论：通过**

**具体原因**

- 查询同时限制 `User.id` 和 `User.is_active = true`。
- 用户不存在或 inactive 都返回 None，并转换为 `ResponsibleUserUnavailable`。
- 更新负责人为 `None` 时跳过用户查询，表示解除负责人。
- `with_for_update()` 锁定已查到的 active User 行，直到当前创建或更新事务结束。
- 该锁用于防止用户校验完成后、Device 提交前并发停用或删除负责人。
- 用户不存在或 inactive 时没有行可锁定，也不需要继续。

测试覆盖：

- 创建时负责人不存在。
- 创建时负责人 inactive。
- 更新为 active 用户。
- 更新为 inactive 用户时设备字段和分类不变。
- 更新为 None 时解除负责人。

**是否需要修改：否**

### 3.5 delete_device 和数据库 CASCADE

**检查位置**

- `backend/app/crud.py:294-303`
- `backend/app/models.py:149-162`
- `backend/app/models.py:296-300`
- 迁移 `backend/app/alembic/versions/b7d4e9f2a1c3_add_device_management_models.py:107-134`
- `backend/tests/crud/test_device.py:267-295`

**审查结论：通过**

**具体原因**

- CRUD 只删除 Device，不删除 Category。
- Link 的 `device_id` 外键为 `ON DELETE CASCADE`。
- Device.categories 使用 `passive_deletes="all"`，由数据库执行关联清理。
- IntegrityError 和其他 Exception 均 rollback 后重新抛出。
- 测试确认 Device 删除后 Link 为 0、Category 仍存在。
- 非 IntegrityError 测试先 flush DELETE，再注入 RuntimeError，确认 rollback 后 Device 和 Link 均恢复。

**是否需要修改：否**

### 3.6 delete_device_category、引用检查和 RESTRICT

**检查位置**

- `backend/app/crud.py:407-442`
- 迁移 `backend/app/alembic/versions/b7d4e9f2a1c3_add_device_management_models.py:117-122`
- `backend/tests/crud/test_device.py:298-408`

**审查结论：通过**

**具体原因**

- 引用数量查询和引用存在判断位于 try 块内。
- 有引用时抛出 `DeviceCategoryInUse`，通用 Exception 路径执行 rollback 后重新抛出。
- 引用数量查询自身发生数据库异常时也会 rollback。
- 并发新增关联导致 FK RESTRICT 时，IntegrityError 转换为 `DeviceCategoryInUse`。
- 其他 IntegrityError 和 Exception 均 rollback 后重新抛出。
- 未引用分类删除成功；引用分类删除失败。
- 测试通过 monkeypatch 让预检查返回 0，再让真实 FK RESTRICT 触发，覆盖并发兜底。

**是否需要修改：否**

### 3.7 list_devices：分类过滤、分页和总数

**检查位置**

- `backend/app/crud.py:306-351`
- `backend/tests/crud/test_device.py:421-466`

**审查结论：通过**

**具体原因**

- 分类筛选 join `DeviceCategoryLink`。
- 数据查询调用 `distinct()`，避免重复 Device。
- count 使用 `count(distinct Device.id)`，避免多对多重复计数。
- 状态、负责人和编号条件同时应用于数据和 count。
- 过滤完成后才应用 offset/limit。
- 无分类筛选时不 join，直接 count Device。

**是否需要修改：否**

当前测试没有专门构造一个多分类 Device 再按一个分类过滤，但 SQL 的 distinct/count distinct 已从结构上防止重复。

### 3.8 selectinload 预加载

**检查位置**

- `backend/app/crud.py:35`
- `backend/app/crud.py:111-130`
- `backend/app/crud.py:324`
- `backend/tests/crud/test_device.py:139-146`

**审查结论：通过**

**具体原因**

- `get_device`、`get_device_by_code` 和 `list_devices` 都应用 `DEVICE_CATEGORIES_LOAD`。
- loader 使用 `selectinload(Device.categories)`。
- 创建和更新后的返回查询通过 `_require_device()`，同样预加载分类。

**是否需要修改：否**

实现避免了读取分类时的逐 Device N+1。测试只验证分类可读取，没有统计 SQL 次数，这属于低优先级覆盖缺口。

### 3.9 CRUD 异常路径和 Session 状态

**检查位置**

- `backend/app/crud.py:192-231`
- `backend/app/crud.py:234-291`
- `backend/app/crud.py:294-303`
- `backend/app/crud.py:378-413`
- `backend/app/crud.py:425-442`

**审查结论：通过**

**具体原因**

- `create_device`、`update_device`：IntegrityError 与通用 Exception 均 rollback。
- `delete_device`：IntegrityError 与通用 Exception 均 rollback。
- `create_device_category`、`update_device_category`：add/update、commit 和 refresh 均处于异常处理范围内。
- `delete_device_category`：引用查询、业务异常、删除、commit、FK 冲突均在异常处理范围内。
- 通用 rollback 后均使用裸 `raise` 重新抛出原始异常，不吞异常。
- IntegrityError 转换为业务异常时使用 `raise ... from exc` 保留原因。

**是否需要修改：否**

原 F-01 风险已解决。

低风险说明：分类操作在 commit 成功后才执行 refresh。如果 refresh 失败，rollback 不能撤销已经提交的数据，只能清理 Session 状态。这是 post-commit 失败的一般限制，不是当前 CRUD 的事务原子性缺陷。

### 3.10 测试是否覆盖关键行为和数据库约束

**检查位置**

- `backend/tests/crud/test_device.py:42-532`
- `backend/tests/utils/device.py`
- `backend/tests/conftest.py:113-127`

**审查结论：通过**

**已覆盖**

- 创建设备编号规范化。
- 更新设备编号规范化。
- 唯一编号预检查和数据库并发唯一冲突。
- 负责人不存在、inactive、更新为 active 和更新为 null。
- 一个设备关联多个分类。
- 分类不存在。
- `category_ids` 未传、空数组、非空替换。
- Device 字段与 Link 在 DML 后失败时回滚。
- 四个指定写操作的非 IntegrityError rollback。
- Device 删除 CASCADE 和 Category 保留。
- Category 引用删除失败、并发 RESTRICT 和未引用删除成功。
- Device 筛选、分类筛选 count 和分页。

**DML 后回滚测试如何保证异常位置**

`install_failing_commit_after_flush()` 替换 `Session.commit` 后会先执行：

```python
db.flush()
raise RuntimeError("forced commit failure")
```

`test_failed_update_after_dml_rolls_back_device_and_links` 在调用 update 前已修改 Device 并替换 Link。failing commit 的 flush 会实际发出 Device UPDATE 和 Link DML，然后再抛出异常。随后 `update_device` 执行 rollback，测试重新查询并确认原设备字段和原 Link 均恢复。

**尚存的测试缺口**

- 没有统计 selectinload 产生的 SQL 次数。
- 没有真实 DBAPI 断连等非 IntegrityError 测试，只通过 flush 后 RuntimeError 验证控制流。
- 没有专门测试多分类设备的分类 count distinct。
- 没有测试 commit 成功后 refresh 失败的数据持久化状态。

这些缺口不会否定当前关键业务行为的覆盖。

## 4. 测试状态说明

按本次任务要求，没有重复运行已经通过的测试。

当前测试源码包含：

- 29 个 Device/Category CRUD 测试。
- 真实 PostgreSQL fixture。
- 真实唯一索引、CASCADE 和 RESTRICT 场景。
- flush 后异常注入的事务回滚场景。

前一轮已记录的测试结果为 Device 测试 29 passed、完整隔离测试 89 passed。本次没有重新执行验证，因此该结果仅作为既有记录，不替代本次源码审查。

## 5. 是否需要修改

### 阻断修改

无。

### 建议修改

在 API 阶段：

1. 将分类名称唯一冲突 IntegrityError 转换为明确 HTTP 409。
2. 将 Device CRUD 业务异常映射为 409/422 等 HTTP 响应。
3. 若未来 CRUD 需要嵌入更大的外层事务，应重新评估通用 rollback 的事务所有权。

### 可选的后续测试

- selectinload SQL 次数回归测试。
- 多分类 Device 按单分类过滤的 count distinct 测试。
- commit 成功后 refresh 失败的异常语义测试。

## 6. 范围声明

- 没有修改任何源代码、测试、模型或迁移。
- 只更新本审计报告。
- 没有执行 Git 操作。
- 没有执行数据库迁移或数据库写入。
- 没有重复运行已经通过的测试。
