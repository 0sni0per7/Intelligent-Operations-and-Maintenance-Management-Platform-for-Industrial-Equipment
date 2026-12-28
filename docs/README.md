# 文档索引

本页把公开访客最需要的内容放在一个入口中。过程档案很多，但阅读项目不需要先打开全部报告。

## 第一次访问

按以下顺序阅读即可理解项目：

1. [根 README](../README.md)：项目定位、已有能力、未实现范围和架构。
2. [本地快速启动](QUICKSTART.md)：安装依赖、准备环境、启动系统并登录。
3. [项目总览与计划](../项目报告/项目总览与计划/项目总览与计划.md)：当前真实范围、里程碑和验收标准。
4. [演示数据说明](../demo-data/README.md)：合成数据字段、映射和手工使用步骤。

当前没有在线 Demo。GitHub 浏览和本地运行入口见 [DEMO_ACCESS.md](../DEMO_ACCESS.md)。

## 本地运行与开发

| 文档 | 用途 |
|---|---|
| [本地快速启动](QUICKSTART.md) | 推荐运行方式、默认端口、环境文件、登录和停止方式 |
| [系统架构](ARCHITECTURE.md) | 浏览器、前端、API、生命周期模块和数据库之间的职责 |
| [设备生命周期](DEVICE_LIFECYCLE.md) | 状态矩阵、软删除、回收站、版本和设备编号规则 |
| [设备历史设计](../项目报告/2026-12/DEVICE_HISTORY_SNAPSHOT_DESIGN_2026-12-25.md) | M7 范围、数据模型、事务、API、权限、前端和验收契约 |
| [后端开发说明](../backend/README.md) | 后端依赖、迁移、测试和邮件模板资料 |
| [前端开发说明](../frontend/README.md) | Vite、Bun、OpenAPI 客户端和 Playwright 资料 |
| [环境变量模板](../.env.example) | 后端、数据库和本地邮件的占位配置 |
| [前端环境变量模板](../frontend/.env.example) | 本地前端访问后端和 Mailpit 的占位配置 |
| [隔离测试数据库模板](../backend/.env.test.example) | 后端隔离测试的占位配置 |

真实 `.env` 和 `backend/.env.test` 只保存在本机并被 Git 忽略，不得提交。

## 界面与演示材料

| 材料 | 内容 |
|---|---|
| [登录界面](../docs/assets/images/login.png) | 本地登录入口 |
| [设备列表](../docs/assets/images/device-list.png) | 合成汽车产业设备、状态和分类 |
| [新建设备](../docs/assets/images/device-create-dialog.png) | 设备编号、名称和基础信息 |
| [状态转换](../docs/assets/images/device-status-dialog.png) | 受控状态与必填原因 |
| [设备回收站](../docs/assets/images/device-recycle-bin.png) | 删除原因、恢复和保留到期时间 |
| [设备生命周期视频](../docs/assets/demo/device-lifecycle-demo.webm) | 约 64 秒真实操作录像，不录制密码输入 |

## 当前项目状态与证据

| 文档 | 状态含义 |
|---|---|
| [项目总览与计划](../项目报告/项目总览与计划/项目总览与计划.md) | 当前范围、里程碑、风险和 `v0.1.0` 验收标准 |
| [公开路线图](../项目报告/项目总览与计划/PUBLIC_ROADMAP_2026-12-23.md) | 已实现范围、后续串行顺序和进入条件 |
| [Release Notes](../release-notes.md) | `v0.1.0` 能力、验证、限制和快速开始 |
| [项目报告归档](../项目报告/README.md) | 归档原则和报告访问入口 |
| [全量项目报告目录](../项目报告/REPORT_CATALOG.md) | 报告清单和文件摘要 |
| [设备生命周期核心验收](../项目报告/2026-12/DEVICE_LIFECYCLE_CORE_ACCEPTANCE_2026-12-07.md) | 当前范围的历史验收证据 |
| [公开基线现场审计](../项目报告/2026-12/PUBLIC_V010_BASELINE_AUDIT_2026-12-23.md) | 2026-12-23 对默认分支、CI 和本地现场的实时核对 |
| [全新克隆验收](../项目报告/2026-12/PUBLIC_V010_FRESH_CLONE_ACCEPTANCE_2026-12-23.md) | 2026-12-23 新克隆启动、核心流程和质量检查结果 |
| [演示材料验收](../项目报告/2026-12/PUBLIC_V010_DEMO_MATERIALS_2026-12-23.md) | 截图、视频、架构图和隐私检查记录 |
| [主 worktree 清理盘点](../项目报告/2026-12/WORKTREE_CLEANUP_INVENTORY_2026-12-23.md) | 隔离备份、内容摘要和删除前审核边界 |
| [v0.1.0 最终验收](../项目报告/2026-12/PUBLIC_V010_RELEASE_ACCEPTANCE_2026-12-24.md) | 默认分支 CI、公开克隆、Release、Tag 和密钥扫描证据 |
| [M7 设备历史实施报告](../项目报告/2026-12/DEVICE_HISTORY_SNAPSHOT_IMPLEMENTATION_REPORT_2026-12-25.md) | 不可变快照、迁移、权限、抽屉和专项测试结果 |
| [GitHub Actions](https://github.com/0sni0per7/Intelligent-Operations-and-Maintenance-Management-Platform-for-Industrial-Equipment/actions) | 最新自动检查结果 |

历史验收不等于本轮重跑。每次发布前都要从公开分支重新克隆并记录当前提交、命令和结果。

## 当前公开版本的目标

`v0.1.0` 只展示已经实现并可运行的能力：

- 认证和角色权限；
- 设备分类、设备列表、创建和编辑；
- 精确设备编号、乐观版本和受控状态转换；
- 软删除、回收站、恢复和批量操作；
- 幂等、生命周期事件和自动化测试；
- 本地运行文档、演示数据和项目展示材料。

归档、审批、设备历史快照、Outbox、WORM、物理硬删除、AI/RAG 和生产部署不在当前版本中。

## 后续设计资料

以下资料用于后续学习和技术规划，不能当作已运行功能：

- [Beta B 总计划](../项目报告/项目总览与计划/BETAB_MASTER_PLAN_2026-12-02.md)；
- [Beta B 最终设计追溯矩阵](../项目报告/2026-12/BETAB_FINAL_DESIGN_TRACEABILITY_MATRIX_2026-12-11.md)；
- [设备生命周期业务基线追溯矩阵](../项目报告/2026-12/BR_001_005_IMPLEMENTATION_TRACEABILITY_MATRIX_2026-12-04.md)。

这些文档已经冻结部分业务或技术决策，但后续模块仍需独立需求、实施授权、测试和验收。

## 按角色阅读

### 第一次了解项目的访客

README → 本地快速启动 → 项目总览与计划 → 最新验收和能力限制。

### 准备本地运行的开发者

本地快速启动 → 环境变量模板 → 后端与前端开发说明 → GitHub Actions 最近运行。

### 审查实现证据的评审者

设备生命周期核心验收 → 公开基线现场审计 → 报告目录 → GitHub Actions。

### 计划继续扩展项目的维护者

项目总览与计划 → Beta B 总计划 → 追溯矩阵 → 下一模块独立需求。
