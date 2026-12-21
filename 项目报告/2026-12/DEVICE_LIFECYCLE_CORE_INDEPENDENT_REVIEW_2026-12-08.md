# 设备生命周期核心独立代码评审报告

> 评审日期：2026-12-08（Asia/Shanghai）
>
> 评审分支：`codex/device-lifecycle-core`
>
> 评审基线：`abdb4547e59b0d20e06be972134a3a1b5a6763d1`
>
> 原始实现范围：`db4291f..abdb454`
>
> 本轮状态：Critical / Important 范围内修复完成；项目负责人已于 2026-12-08 接受当前范围，修改尚未提交

## 1. 评审范围

本轮读取并核对了：

- BR-001 至 BR-005 正式业务裁决。
- BR-001 至 BR-005 实现追溯矩阵。
- 设备生命周期核心 12 任务实施计划与 SDD 台账。
- `db4291f..abdb454` 整分支评审包及实际源码差异。
- 后端模型、迁移、命令、查询、API、权限、事务、幂等和测试。
- 前端生成 Client、设备写入、状态、回收站、批量操作和 Playwright 验收。

明确不在本轮范围：

- BR-001 R15-R20 到期硬删除、Outbox、WORM 审计和设备历史安全闸门。
- BR-002 T07 设备历史快照。
- BR-005 T12 历史设备受控导入。
- BR-004 审批领域实现。

## 2. 评审结论

原始分支的主要业务路径和 219 项测试整体成立，但独立评审发现以下 Critical / Important 问题，必须修复后才能作为最终评审干净的分支候选。

| 级别 | 问题 | 业务或工程影响 | 处理结果 |
|---|---|---|---|
| Important | 所有状态转换都被要求填写原因 | 违反 BR-005：目标状态为 `idle` 时原因不是必填 | 已修复后端 Schema、命令和前端表单 |
| Important | 删除类命令的幂等重放未比较完整请求载荷 | 同一幂等键配不同 `expected_version` 会错误返回旧结果 | 已增加设备原版本证据并校验 actor、版本、原因、说明和到期时间 |
| Important | 幂等事件只在获锁前查询一次 | 并发重复请求可能返回版本冲突，而不是原幂等结果 | 所有状态变更命令在取得设备行锁后再次复查幂等事件 |
| Important | `crud.delete_device()` 物理删除入口仍存在 | BR-003 关闭后仍保留可被未来代码误用的硬删除路径 | 已删除该 CRUD 入口及旧物理删除测试 |
| Important | 批量恢复没有二次确认 | 违反 BR-001：批量恢复必须二次确认 | 已增加确认对话框；批量删除和恢复均具备二次确认 |
| Important | 批处理只捕获领域异常 | 数据库异常会中断整批请求并丢失逐项结果 | 已捕获 SQLAlchemy 异常并返回单项失败结果 |
| Medium | 空白保留期变更理由和更正说明可通过 API | 产生无语义的事件说明 | 已在请求 Schema 中统一 trim 并拒绝空白值 |
| Medium | OpenAPI 测试只覆盖旧设备与分类操作 | 新状态、回收站、批量接口契约缺少回归保护 | 已扩展为 17 个设备域操作契约检查 |
| Medium | 若直接修改已执行迁移，已有环境不会自动补列 | 从原 `d1f2e3a4b5c6` 升级可能缺列 | 保留原迁移并新增 `e6b1c2d3f4a5` 后续 revision |
| Medium | 前端重试会重新生成幂等键 | 网络结果不确定时可能失去重放保护 | 删除、状态、恢复、保留期、更正和批量操作均复用未完成命令的幂等键 |

未发现仍在业务 API 中可触发物理删除设备、通用资料更新修改状态或大小写折叠的新路径。

## 3. 关键修复

### 3.1 BR-005 原因策略

- `DeviceStatusTransitionRequest.reason` 改为可选，默认空字符串。
- 命令先校验状态矩阵，再校验原因：
  - 非法转换始终返回矩阵冲突。
  - 目标不是 `idle` 时原因必须非空。
  - 目标为 `idle` 时允许空原因，并仍追加状态事件。
- 前端状态对话框按目标状态动态显示必填标记。
- 重新生成 Client，`reason` 在 TypeScript 契约中变为可选。

### 3.2 幂等与并发

- `DeviceDeletionEvent` 新增 `device_version_before`。
- 新增 Alembic revision `e6b1c2d3f4a5`，可从原 `d1f2e3a4b5c6` 正常升级和回滚。
- 删除、恢复、保留期调整和原因更正的幂等重放校验：
  - 设备 ID；
  - 操作类型；
  - actor；
  - 原始 `expected_version`；
  - 操作载荷中的原因、说明和到期时间。
- 状态事件重放额外校验 `version_before == expected_version`。
- 命令取得设备行锁后再次查询幂等事件，覆盖并发重复提交。
- 历史删除事件缺少原版本证据时回填为版本 `1`，使旧幂等键宁可失败关闭，也不误判为可重放。

### 3.3 物理删除残留

- 删除 `crud.delete_device()`。
- 删除旧 CRUD 中“删除设备并清理关联”的测试。
- 保留分类删除相关逻辑。
- 正常设备 DELETE 只调用生命周期软删除命令。

### 3.4 批量操作

- 批量软删除和批量恢复逐项保存点事务。
- 每项成功独立提交，失败不回滚成功项。
- 领域异常和数据库异常均转换为逐项失败结果。
- 前端批量删除和批量恢复均提供二次确认。
- 未完成命令在重试时复用幂等键；载荷变化时生成新键。

## 4. 验证证据

### 4.1 后端

```text
python scripts/run_isolated_tests.py device-lifecycle-core-review
```

最终结果：

```text
229 passed
total coverage: 93%
```

新增迁移路径真实执行：

```text
alembic downgrade d1f2e3a4b5c6
alembic upgrade head
```

两条命令均通过，当前 Alembic head：

```text
e6b1c2d3f4a5
```

静态检查：

```text
ruff check app tests         -> All checks passed
mypy --no-incremental app    -> Success: no issues found in 33 source files
python -m compileall -q app  -> passed
```

### 4.2 前端

```text
bun test tests-bun
bunx tsc -p tsconfig.build.json
bun run lint
bunx vite build
```

结果：

```text
9 Bun tests passed
TypeScript passed
Biome checked 94 files
Vite transformed 2524 modules and built successfully
```

### 4.3 系统 Chrome 真实验收

```text
DEVICE_LIFECYCLE_REAL_E2E=1
PLAYWRIGHT_BASE_URL=http://127.0.0.1:15173
VITE_API_URL=http://127.0.0.1:18000
PLAYWRIGHT_USE_SYSTEM_CHROME=1
```

结果：

```text
5 passed
```

覆盖：

1. 大小写敏感编号创建。
2. 软删除、回收站和单设备恢复。
3. `in_service -> idle` 无原因转换。
4. 非法 `scrapped` 目标不显示。
5. 批量删除部分成功。
6. 批量恢复二次确认和成功恢复。
7. 普通用户不能访问回收站。

Windows 当前排除端口导致 `5173` 返回 `EACCES`，本轮真实浏览器验收使用未排除的 `15173`；数据库仍为隔离 `127.0.0.1:55433/app_test`。

## 5. 当前边界

- 本轮修改留在原 Native worktree 工作区，尚未创建新提交。
- 本轮不改变下述延期边界：
  - 到期物理硬删除；
  - 事务性 Outbox；
  - WORM 审计；
  - 硬删除异常任务和重试；
  - 永久设备历史档案；
  - 历史设备受控导入；
  - BR-004 审批实现。
- 工程验证通过不等同于项目负责人最终验收。
- 只有用户明确接受后，才应进入开发分支收尾和合并决策。

## 6. 最终意见

当前评审范围内未发现仍未处理的 Critical 或 Important 问题。设备生命周期核心可以进入负责人最终验收；物理硬删除仍未实现，不能随本次核心能力一并接受。

项目负责人已于 2026-12-08 接受当前设备生命周期核心范围。该接受不包含到期物理硬删除、事务性 Outbox、WORM 审计、永久设备历史档案、历史设备受控导入和 BR-004 审批实现。
