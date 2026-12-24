# Release Notes

## 0.1.0 (2026-12-24)

### Device Lifecycle Local MVP

`v0.1.0` 是工业设备智能运维管理平台的第一个本地展示版本，聚焦设备管理与受控设备生命周期。

### 主要能力

- 用户注册、登录、超级管理员和普通用户权限控制；
- 设备分类、设备列表、筛选、分页、创建、编辑和查询；
- 设备编号保留大小写，使用精确唯一约束；
- 版本字段与 `expected_version` 并发冲突检测；
- 状态矩阵、非 `idle` 转换原因和追加式状态事件；
- 软删除、回收站、单设备恢复、批量软删除和批量恢复；
- 幂等键、完整请求载荷校验和追加式删除事件；
- React、FastAPI、PostgreSQL 和 Alembic 的完整本地运行链路；
- 后端隔离测试、Bun、TypeScript、Biome、Vite 和 Playwright 验证。

### 文档与演示

- 项目化 README、文档索引和本地快速启动；
- 系统架构图与设备生命周期图；
- 合成的汽车产业演示数据；
- 5 张真实界面截图和约 64 秒操作视频；
- 全新克隆运行、质量检查、隐私检查和清理审计记录。

### 验证摘要

在公开候选提交的全新克隆环境中：

- 后端：`229 passed`，总覆盖率 `93%`；
- Bun：`9 passed`；
- TypeScript：通过；
- Biome：94 个文件通过；
- Vite：2524 个模块完成生产构建；
- Playwright：`5 passed`；
- Alembic current/head：`e6b1c2d3f4a5`；
- 本地文档链接和演示材料敏感信息扫描通过。

### 未包含

本版本不提供在线 Demo 或生产部署，也不包含设备历史快照、归档实现、审批实现、AI/RAG、可靠 Outbox、WORM、永久档案和物理硬删除。

当前界面和仓库保持个人学习项目定位。上游 FastAPI Full Stack Template 的 MIT 许可与来源继续保留。

### 快速开始

请阅读 [本地快速启动](docs/QUICKSTART.md) 和 [文档索引](docs/README.md)。
