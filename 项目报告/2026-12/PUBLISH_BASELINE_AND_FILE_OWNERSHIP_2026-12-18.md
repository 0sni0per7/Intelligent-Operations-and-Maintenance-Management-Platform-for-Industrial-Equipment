# 发布基线、文件归属与后续处理决定

> 计划任务日期：2026-12-18（Asia/Shanghai）
>
> 记录性质：GitHub MVP 发布准备阶段的基线确认记录
>
> 记录依据：当前会话中的 Git 状态、分支关系、文件哈希和逐文件差异比较
>
> 记录边界：本次记录没有重新运行测试，没有修改业务代码，没有读取 `.env` 内容。

## 1. 结论

发布代码和配置以以下几项为准：

```text
分支：codex/device-lifecycle-integration
HEAD：ec4b4686682a67f6d75a2f2548fa0f3b13bef9a2
提交说明：merge: integrate cleaned device lifecycle baseline
```

该合并提交的两个父提交为：

```text
97f12a5be786f25a077157ec7866a2135c480da8
a6a6cf12ab9415b4ffbfe7f44e9eb20a77165f75
```

主工作区中的旧候选代码和主工作区中的改动不作为当前发布分支的代码来源。`master@97f12a5` 保留不变；后续是否更新 `master`、如何推送集成分支，需要单独确认。

## 2. 当前 worktree、分支和提交

| 工作区 | 分支 | HEAD | 当前状态 |
|---|---|---|---|
| `D:\work\python\Intelligent Operations and Maintenance Management Platform for Industrial Equipment` | `master` | `97f12a5be786f25a077157ec7866a2135c480da8` | 仍有 22 个未暂存已跟踪修改和大量未跟踪文件；未改动 |
| `D:\Tool\ChatGPT\worktrees\device-lifecycle-core\Intelligent Operations and Maintenance Management Platform for Industrial Equipment` | `codex/device-lifecycle-core` | `a6a6cf12ab9415b4ffbfe7f44e9eb20a77165f75` | 清理提交后 worktree 干净；未合并、未推送 |
| `D:\Tool\ChatGPT\worktrees\device-lifecycle-integration\Intelligent Operations and Maintenance Management Platform for Industrial Equipment` | `codex/device-lifecycle-integration` | `ec4b4686682a67f6d75a2f2548fa0f3b13bef9a2` | 已完成设备分支合并，worktree 干净；未推送 |

共同祖先：

```text
6d295149eac594bc6a8b42b77d5f1d04373324b8
```

## 3. 已确认的归属决定

1. 发布代码和配置以 `codex/device-lifecycle-integration@ec4b468` 为唯一基线。
2. 主工作区中的旧候选代码和旧候选配置不合并到集成基线，暂时不删除，保留原地等待后续确认。
3. 项目报告保留主工作区中较新的版本；3 个内容不同的报告和 9 个仅存在于主工作区的报告，后续作为独立文档整理处理，不混入代码提交。
4. `.idea/` 下 8 个本地 IDE 配置文件不纳入 Git。
5. 设备分支中的两个误操作文件已通过清理提交 `a6a6cf1` 删除；合并后的集成分支中也不存在这两个文件。

## 4. 主工作区文件归属盘点

### 4.1 已修改的已跟踪文件：22 个

- 12 个与设备基线内容一致，已被集成基线覆盖；
- 10 个与设备基线内容不同，判定为不进入发布代码基线。

内容不同的 10 个文件为：

```text
backend/app/api/main.py
backend/app/crud.py
backend/app/models.py
backend/scripts/run_isolated_tests.py
backend/tests/conftest.py
frontend/src/client/index.ts
frontend/src/client/sdk.gen.ts
frontend/src/client/types.gen.ts
frontend/src/components/Sidebar/AppSidebar.tsx
frontend/src/routeTree.gen.ts
```

### 4.2 未跟踪的代码和配置文件：22 个

- 12 个与设备基线内容一致；
- 10 个与设备基线内容不同，不作为发布代码基线。

内容不同的 10 个文件为：

```text
backend/app/api/device_errors.py
backend/app/api/routes/devices.py
backend/tests/api/routes/test_device_categories.py
backend/tests/api/routes/test_devices.py
backend/tests/api/test_openapi_contract.py
backend/tests/crud/test_device.py
backend/tests/test_test_environment_security.py
backend/tests/utils/device.py
frontend/src/components/Devices/columns.tsx
frontend/src/routes/_layout/devices.tsx
```

其中 `backend/tests/api/routes/test_device_categories.py` 的主要差异是导入顺序，功能内容相同。

### 4.3 项目报告：62 个

- 50 个与设备基线内容一致；
- 3 个内容不同，主工作区版本更长、更完整，建议保留用于后续文档整理；
- 9 个仅存在于主工作区，建议保留用于后续文档整理。

内容不同的 3 个报告：

```text
项目报告/2026-12/DESIGN_BATCH_D152_D211_WORKING.md
项目报告/项目总览与计划/BETAB_MASTER_PLAN_2026-12-02.md
项目报告/项目总览与计划/工业设备智能运维管理平台_项目总记忆_2026-11-25_更新版.md
```

仅存在于主工作区的 9 个报告：

```text
项目报告/2026-12/BETAB_FINAL_DESIGN_TRACEABILITY_MATRIX_2026-12-11.md
项目报告/2026-12/DESIGN_BATCH_D152_D211_SUMMARY.md
项目报告/2026-12/DESIGN_BATCH_D152_D171_SUMMARY.md
项目报告/2026-12/GITHUB_OPEN_SOURCE_READINESS_ASSESSMENT_2026-12-14.md
项目报告/2026-12/PROJECT_PROGRESS_AUDIT_2026-12-14.md
项目报告/2026-12/PROJECT_PROGRESS_AUDIT_2026-12-17.md
项目报告/2026-12/WEEKLY_STAGE_SUMMARY_2026-12-11.md
项目报告/项目总览与计划/GITHUB_MVP_LAUNCH_PLAN_2026-12-14.md
项目报告/项目总览与计划/GITHUB_MVP_LAUNCH_PLAN_2026-12-17.md
```

### 4.4 本地 IDE 文件

`.idea/` 下 8 个文件不在设备基线中，不纳入 Git，也不进入发布分支。

## 5. 分类依据

1. 文件哈希比较显示，主工作区多数旧代码/配置文件是设备基线早期候选版本或冗余版本。
2. 主工作区旧代码中包含设备编号转大写、物理删除设备和禁用操作占位按钮等早期实现痕迹，与当前已确认的设备生命周期规则不一致，不应覆盖集成基线。
3. 前端自动生成客户端文件和类型文件在集成基线中更完整。
4. 主工作区中的项目报告行数和内容明显多于集成基线中的旧版本，因此建议保留为后续文档整理输入，而不是直接丢弃。
5. 两个误操作文件 `t-Path .DAY4_CI_HARDENING_REPORT.md` 和 `tatus --short` 已从设备分支清理提交中删除；合并后的集成分支中不存在这两个文件。

## 6. 后续处理边界

- 主工作区旧代码暂不删除，后续如要清理或覆盖，必须单独确认并说明恢复方式。
- 3 个不同报告和 9 个仅存在于主工作区的报告，后续单独确认是否纳入集成分支文档提交。
- `.env` 仍被 Git 跟踪，需要在后续敏感配置步骤单独检查和处理，不在本记录中写入任何密钥。
- 集成基线尚未重新运行测试，后续需记录 commit、命令、通过结果和迁移 head。
- 集成分支尚未推送；合并提交只在本地。
- 2027-01-04 及以后计划日期仍为暂定，需核对 2027 年官方节假日安排。

## 7. 验证证据

本轮使用过的主要只读验证方式：

1. `git worktree list --porcelain`：确认三个 worktree、分支和 HEAD；
2. `git rev-parse`：确认 `97f12a5`、`a6a6cf1`、`ec4b468` 及共同祖先；
3. `git merge-base` / `git rev-list --left-right --count`：确认分支分叉关系；
4. `git show --stat --oneline HEAD`：确认设备分支清理提交只删除两个误操作文件；
5. PowerShell 文件哈希和 `Compare-Object`：比较主工作区与集成 worktree 的代码、配置和项目报告；
6. `git ls-tree`：确认误操作文件已不在集成合并提交树中，报告迁移路径存在。
