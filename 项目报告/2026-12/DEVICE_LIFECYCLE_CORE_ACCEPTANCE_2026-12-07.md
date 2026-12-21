# 设备生命周期核心验收报告

> 验收日期：2026-12-07（Asia/Shanghai）
>
> 独立评审修订：2026-12-08（Asia/Shanghai）
>
> 实施计划：`项目报告/2026-12/DEVICE_LIFECYCLE_CORE_IMPLEMENTATION_PLAN_2026-12-07.md`
>
> 实现基线：`abdb4547e59b0d20e06be972134a3a1b5a6763d1` + 2026-12-08 独立评审修复（尚未提交）
>
> 结论性质：工程与隔离真实环境验收证据；项目负责人已于 2026-12-08 接受当前设备生命周期核心范围
>
> 独立评审报告：`项目报告/2026-12/DEVICE_LIFECYCLE_CORE_INDEPENDENT_REVIEW_2026-12-08.md`

## 1. 结论

设备生命周期核心计划中的 12 个实施任务已完成并通过验证。

项目负责人于 2026-12-08 明确接受当前设备生命周期核心范围。该接受仅覆盖本报告列出的已实施和已验证能力，不包含第 6 节所列延期事项。

通过范围：

- 设备编号大小写敏感。
- 设备记录版本和乐观并发。
- 新设备默认 `idle`，普通资料更新不能修改状态。
- 软删除、删除周期、删除原因和追加式更正。
- 回收站、恢复和单设备保留期调整。
- 受控状态转换矩阵和追加式状态事件。
- 批量软删除、批量恢复和逐项结果。
- 设备创建、编辑、软删除、状态、回收站和批量操作界面。
- OpenAPI Client 和 TanStack 路由树同步。

未通过或未实施范围：

- 到期物理硬删除。
- 可靠审计投递和 WORM。
- 事务性 Outbox 分发。
- 硬删除异常任务、重试和告警。
- 设备历史档案安全闸门与永久档案。
- 审批 BR-004 实现。
- 历史设备受控导入。

**物理硬删除功能未实现，也不能被本次报告接受。**

## 2. 环境与隔离

| 项目 | 值 |
|---|---|
| 操作系统 | Windows |
| Python | 3.14.10 |
| FastAPI | 0.141.1 |
| PostgreSQL | 18（Docker Compose `db-test`） |
| 数据库身份 | `127.0.0.1:55433/app_test` |
| Backend | `127.0.0.1:18000` |
| Frontend | 原验收 `http://localhost:5173`；2026-12-08 复验 `http://127.0.0.1:15173`（5173 被 Windows 排除） |
| Bun | 1.4.4 |
| TypeScript | 6.0.3 |
| Playwright | 1.64.1 |
| 浏览器 | 系统 Chrome `158.0.8127.108` |

隔离要求：

- 未使用开发数据库 `app`。
- 未修改顶层 `.env`。
- 测试数据库 runner 在每次运行前重建 `public` schema。
- 真实验收结束后 FastAPI 和 Vite 已停止。
- 数据库测试 runner 在浏览器验收后再次重置测试库并执行完整回归。

## 3. 数据库迁移

新增迁移：

- `c9e8d7c6b5a4_make_device_code_case_sensitive.py`
- `d1f2e3a4b5c6_add_device_lifecycle_tables.py`
- `e6b1c2d3f4a5_add_deletion_event_device_version.py`

当前 Alembic head：

```text
e6b1c2d3f4a5
```

数据库新增或调整：

- `device.version`，默认值为 `1`。
- `device_deletion_cycle`。
- `device_deletion_event`。
- `device_status_event`。
- 单设备最多一个活动删除周期。
- 删除事件和状态事件幂等键唯一。
- 删除事件保存操作前设备版本，用于完整幂等重放校验。
- 设备编号大写 CHECK 已删除。

迁移路径已从 `d1f2e3a4b5c6` 回滚后重新升级到 `e6b1c2d3f4a5`，升级与回滚均通过。

## 4. 自动化验证结果

### 4.1 后端完整隔离测试

命令：

```text
python scripts/run_isolated_tests.py device-lifecycle-core
```

结果：

```text
229 passed
total coverage: 93%
```

新增生命周期核心覆盖率：

| 模块 | 覆盖率 |
|---|---:|
| `device_lifecycle/models.py` | 100% |
| `device_lifecycle/schemas.py` | 96% |
| `device_lifecycle/rules.py` | 95% |
| `device_lifecycle/queries.py` | 92% |
| `device_lifecycle/commands.py` | 93% |
| `api/routes/device_status.py` | 100% |
| `api/routes/device_recycle_bin.py` | 81% |
| `api/routes/devices.py` | 96% |

### 4.2 前端检查

| 检查 | 结果 |
|---|---|
| Bun 单元/模型测试 | `9 passed` |
| TypeScript build check | 通过 |
| Biome lint | 94 files checked，无修复 |
| Vite production build | 2524 modules transformed，通过 |

### 4.3 Playwright 真实环境

命令配置：

```text
DEVICE_LIFECYCLE_REAL_E2E=1
PLAYWRIGHT_BASE_URL=http://localhost:5173
VITE_API_URL=http://127.0.0.1:18000
PLAYWRIGHT_USE_SYSTEM_CHROME=1
```

结果：

```text
5 passed
```

覆盖：

1. 超级管理员真实认证。
2. 设备创建及大小写不同编号共存。
3. 软删除和原因选择。
4. 回收站展示和恢复。
5. 状态转换及非法 `scrapped` 目标不显示。
6. 批量删除中一台成功、一台因陈旧版本失败。
7. 批量恢复必须经过二次确认。
8. `in_service -> idle` 可以空原因完成。
9. 普通用户不能访问回收站。

### 4.4 独立评审修复

2026-12-08 独立评审确认并修复：

- `idle` 目标不再错误地强制要求原因。
- 删除类命令在获锁后复查幂等事件，并校验 actor、`expected_version` 和完整操作载荷。
- 状态事件幂等重放校验原始设备版本。
- 移除 `crud.delete_device()` 物理删除入口和旧物理删除测试。
- 批量软删除/恢复将数据库异常转换为逐项失败结果。
- 批量恢复增加二次确认。
- 前端未完成命令重试复用幂等键。
- 保留期变更理由和原因更正说明拒绝空白值。
- 新增后续 Alembic revision，保证已有 `d1f2e3a4b5c6` 数据库可升级。
- OpenAPI 契约检查扩展到 17 个设备域操作。

## 5. BR 规则验收追溯

### 5.1 BR-001 已通过

| 测试 ID | 结果 | 证据 |
|---|---|---|
| BR001-T01 | PASS | 软删除保留 Device、创建活动删除周期 |
| BR001-T02 | PASS | 删除原因受控，`other` 强制说明 |
| BR001-T03 | PASS | 原因更正追加事件并保留原删除事件 |
| BR001-T04 | PASS | 恢复后再次删除创建新周期 |
| BR001-T05 | PASS | 保留期调整只改变当前删除周期 |
| BR001-T06 | PASS | 普通列表排除回收站，普通用户不能查询回收站 |
| BR001-T07 | PASS | 回收站设备禁止状态转换，普通资源入口不可编辑 |
| BR001-T08 | PASS | 回收站设备原始编号继续占用 |
| BR001-T09 | PASS | 恢复关闭周期并回到普通列表 |
| BR001-T10 | PASS | 批量软删除/恢复逐项处理并返回结果 |

### 5.2 BR-002 已通过

| 测试 ID | 结果 | 证据 |
|---|---|---|
| BR002-T01 | PASS | 创建后保留大小写并清理首尾空白 |
| BR002-T02 | PASS | 更新后保留大小写 |
| BR002-T03 | PASS | 大小写不同编号可以共存 |
| BR002-T04 | PASS | 完全相同的编号冲突 |
| BR002-T05 | PASS | 查询和筛选大小写敏感 |
| BR002-T06 | PASS | 回收站继续占用精确编号 |
| BR002-T08 | PASS | OpenAPI 描述大小写敏感语义 |

BR002-T07：设备历史快照未实施，归入设备历史档案后续计划。

### 5.3 BR-005 已通过

| 测试 ID | 结果 | 证据 |
|---|---|---|
| BR005-T01 | PASS | 新设备默认 `idle`，创建禁止传状态 |
| BR005-T02 | PASS | 全部合法转换通过 |
| BR005-T03 | PASS | 全部未列转换失败关闭 |
| BR005-T04 | PASS | 非 `idle` 目标要求非空原因 |
| BR005-T05 | PASS | 只有 `retired` 可以进入 `scrapped` |
| BR005-T06 | PASS | `scrapped` 无出边 |
| BR005-T07 | PASS | 普通资料更新禁止 `status` |
| BR005-T08 | PASS | 陈旧 `expected_version` 返回冲突 |
| BR005-T09 | PASS | 成功转换追加完整状态事件 |
| BR005-T10 | PASS | 软删除/恢复保持业务状态，回收站禁止转换 |
| BR005-T11 | PASS | 同状态和同幂等键不重复写入事件 |

BR005-T12：历史设备受控导入未实施，属于单独设计。

### 5.4 BR-003

候选实现已经按 BR-001、BR-002、BR-005 完成整改并重新生成全部工程与验收证据。

结论更新：

- 项目负责人已于 2026-12-08 接受当前设备生命周期核心范围。
- 当前范围内的设备生命周期核心代码已完成项目最终验收，可以退出“候选实现”状态。
- 物理硬删除、可靠审计、设备历史档案、受控导入和 BR-004 审批实现仍不属于本次验收范围。

### 5.5 BR-004

未进入审批实现。审批域继续服从 Beta B D186-D211 设计流程。

## 6. 明确延期事项

以下内容不包含在本计划实施和验收中：

- BR-001-T11 至 T15。
- BR-002-T07 设备历史快照。
- BR-005-T12 历史设备受控导入。
- BR-004 审批领域实现。

延期原因：

- 永久设备历史档案模型未实施。
- 可靠审计 sink/WORM 契约未冻结。
- Outbox dispatcher 和后台 worker 部署未实施。
- 审批实现需先完成 D186-D211。

## 7. 当前限制与风险

| 编号 | 说明 |
|---|---|
| L01 | 物理硬删除未实现；到期设备目前仍保留在测试/业务数据库中 |
| L02 | 删除和状态事件已经追加写入数据库，但尚未投递到独立 WORM 审计系统 |
| L03 | 设备历史档案快照尚未实现 |
| L04 | 测试中的 Starlette/httpx 弃用 warning 仍存在，不影响本次结果 |
| L05 | Windows 工作区 ACL 导致 pytest cache warning；不影响测试结果 |
| L06 | 隔离 FastAPI 使用项目开发占位密钥，仅用于 `app_test`，不能用于部署 |

## 8. 验收状态

工程验证：通过。

隔离真实环境集成验证：通过。

项目负责人最终验收：已接受当前设备生命周期核心范围（2026-12-08）。

本次接受不包含第 6 节明确延期事项，也不代表分支已经提交、合并或部署。

