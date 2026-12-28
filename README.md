# 工业设备智能运维管理平台

面向工业设备管理场景的全栈学习项目。`v0.1.0` 展示设备管理与生命周期核心；当前公开默认分支继续加入 M7 设备历史快照实现，等待下一版本收口。

> 当前状态：`v0.1.0` 已发布；M7 设备历史快照已在后续默认分支实现并通过验证。项目保持本地运行和 GitHub 展示方式，不提供在线 Demo。
>
> 这是个人学习项目，不是已经投入生产的工业系统。

[快速启动](docs/QUICKSTART.md) · [文档索引](docs/README.md) · [公开路线图](项目报告/项目总览与计划/PUBLIC_ROADMAP_2026-12-23.md) · [项目总览与计划](项目报告/项目总览与计划/项目总览与计划.md) · [演示数据](demo-data/README.md)

## 当前能做什么

| 能力 | 当前范围 |
|---|---|
| 认证与权限 | 注册、登录、超级管理员和普通用户权限控制 |
| 设备分类 | 分类数据模型、API 和前后端交互 |
| 设备管理 | 列表、筛选、分页、创建、编辑和查询 |
| 设备编号 | 保留大小写、清理首尾空白，并使用精确编号唯一约束 |
| 并发控制 | 使用版本字段和 `expected_version` 检测并发修改冲突 |
| 生命周期 | 受控状态转换、状态事件和转换原因校验 |
| 删除与恢复 | 软删除、回收站、单设备恢复、批量软删除和批量恢复 |
| 操作可靠性 | 幂等键、完整请求载荷校验和追加式生命周期事件 |
| 设备历史 | 不可变完整快照、字段差异、领域证据关联、游标查询、SHA-256 完整性和只读抽屉 |
| 工程验证 | 后端隔离测试、前端模型测试、静态检查、生产构建和 Playwright 测试 |

设备创建后默认处于 `idle` 状态。状态转换只允许经过确认的矩阵；非 `idle` 目标必须提供原因；`scrapped` 是永久终态。

## 项目界面

以下截图来自本地全新克隆和合成演示数据，不含真实凭据、个人设备或生产地址。

![设备列表与筛选](docs/assets/images/device-list.png)

![设备状态转换](docs/assets/images/device-status-dialog.png)

![设备回收站](docs/assets/images/device-recycle-bin.png)

[观看 64 秒设备生命周期演示视频](docs/assets/demo/device-lifecycle-demo.webm)

## 当前不包含什么

以下内容没有计入当前公开范围，不能视为已经实现：

- 硬删除后的永久历史档案和 WORM；
- 归档子系统和审批子系统实现；
- 可靠 Outbox、WORM、永久档案和物理硬删除；
- 数据采集、实时监控、故障预警、预测性维护、工单、备件和经营报表；
- AI 故障诊断、RAG 与 Agent 工作流；
- 历史设备受控导入和自动演示数据导入；
- 在线 Demo 或生产部署。

归档、审批和 AI/RAG 等模块保留在后续路线图中。设计资料只代表设计完成，不代表已经有可运行实现。

## 快速开始

第一次运行时，推荐阅读 [快速启动](docs/QUICKSTART.md)。说明包含两种本地运行方式：

1. 使用 Docker Compose 启动后端、数据库和已构建前端，适合只想查看项目的人。
2. 分别启动后端和 Vite 前端，适合继续开发的人。

不要提交真实 `.env`、密码、部署密钥或其他凭据。仓库只保留环境变量模板和合成的演示数据。

## 架构

```mermaid
flowchart TD
    B[浏览器] --> R[React + TanStack Router]
    R --> C[OpenAPI 生成客户端]
    C --> A[FastAPI 路由与权限]
    A --> L[设备生命周期应用层]
    L --> RULES[状态矩阵与规则]
    L --> CMD[命令、版本、幂等与事件]
    L --> Q[查询与回收站]
    L --> H[设备历史与摘要验证]
    CMD --> DB[(PostgreSQL)]
    Q --> DB
    H --> DB
```

详细说明见 [系统架构](docs/ARCHITECTURE.md) 和 [设备生命周期](docs/DEVICE_LIFECYCLE.md)。

当前公开提交的技术栈：

- 后端：Python 3.14、FastAPI、Pydantic、SQLModel、SQLAlchemy；
- 数据库：PostgreSQL 18、Alembic；
- 前端：React 19、TypeScript、Vite、TanStack Router、TanStack Query、TanStack Table；
- 样式与组件：Tailwind CSS、Radix UI、shadcn/ui 风格组件；
- 工具与测试：Bun、Biome、Pytest、Playwright、Docker Compose 和 GitHub Actions。

## 仓库结构

```text
backend/
├─ app/
│  ├─ api/                 # API 路由和错误定义
│  ├─ core/                # 配置、安全和数据库
│  ├─ device_lifecycle/    # 规则、命令、查询、模型和请求契约
│  └─ alembic/             # 数据库迁移
├─ scripts/                # 隔离测试、OpenAPI 和启动脚本
└─ tests/                  # 后端自动化测试

frontend/
├─ src/components/Devices/ # 设备管理组件
├─ src/routes/             # 页面路由
├─ tests/                  # Playwright 测试
└─ tests-bun/              # Bun 模型与工具测试

demo-data/                 # 合成的汽车产业演示设备
docs/                      # 项目入口、快速启动和文档索引
项目报告/                   # 路线图、设计、验收和阶段审计
.github/workflows/          # 自动测试与手动部署工作流
compose.yml                # 本地服务定义
compose.test.yml           # 隔离测试数据库
```

## 质量与验证

公开分支使用 GitHub Actions 执行以下检查：

- Test Backend：隔离数据库上的后端测试与覆盖率检查；
- Test Docker Compose：构建并启动后端和已构建前端；
- Playwright Tests：在隔离环境运行关键设备生命周期流程；
- Zizmor：检查工作流安全；
- Conflict detector：检测冲突标记；
- Smokeshow：展示测试覆盖率报告；
- Deploy：仅手动触发，普通推送不会自动部署。

工作流运行记录见 [GitHub Actions](https://github.com/0sni0per7/Intelligent-Operations-and-Maintenance-Management-Platform-for-Industrial-Equipment/actions)。历史验收结果、测试命令和证据以 [项目报告归档](项目报告/README.md) 为准；历史测试数字不会被当作本次新克隆的实时复验结果。

## Roadmap

当前顺序已确定为串行推进，不设置固定发布日期：

| 阶段 | 状态 | 说明 |
|---|---|---|
| 设备生命周期核心 | 当前范围已验收 | 认证、设备读写、状态、软删除、恢复、批量、幂等和权限 |
| 公开代码基线与 CI | 已建立 | 干净公开快照、默认分支、自动测试和密钥扫描 |
| `v0.1.0` 本地展示 | 已发布 | README、快速启动、新克隆验收、截图、演示材料、清理和 Release |
| 设备历史快照 | 当前实现完成 | 不可变快照、差异、旧证据、权限、API、抽屉与分层验证；等待下一版本发布 |
| 归档最小闭环 | 后续 | 设计资料已存在，尚未实施 |
| 审批最小闭环 | 后续 | Beta B 设计已冻结，尚未获得实施授权 |
| AI/RAG 验证原型 | 后续 | 必须在设备、历史和档案数据稳定后单独立项 |
| 生产审计与高级删除 | 条件性后续 | Outbox、WORM、永久档案和物理硬删除仅在真实生产或合规需求明确后立项 |

完整范围和进入条件见 [项目总览与计划](项目报告/项目总览与计划/项目总览与计划.md)。

## 文档入口

- [文档总索引](docs/README.md)
- [本地快速启动](docs/QUICKSTART.md)
- [公开路线图](项目报告/项目总览与计划/PUBLIC_ROADMAP_2026-12-23.md)
- [v0.1.0 Release Notes](release-notes.md)
- [本地演示与 GitHub 浏览入口](DEMO_ACCESS.md)
- [汽车相关产业演示数据](demo-data/README.md)
- [项目总览与计划](项目报告/项目总览与计划/项目总览与计划.md)
- [全量项目报告目录](项目报告/REPORT_CATALOG.md)
- [后端开发说明](backend/README.md)
- [前端开发说明](frontend/README.md)

## 许可证与来源

本项目基于 [FastAPI Full Stack Template](https://github.com/fastapi/full-stack-fastapi-template) 二次开发。上游模板继续遵循仓库中的 [MIT License](LICENSE)，本项目的业务代码、设计、报告和演示数据与模板原有功能明确区分。
