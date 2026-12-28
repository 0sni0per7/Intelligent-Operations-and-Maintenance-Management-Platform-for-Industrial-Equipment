# 系统架构

本页解释 `v0.1.0` 中浏览器、前端、后端、数据库和设备生命周期模块之间的关系。

## 1. 整体结构

```mermaid
flowchart TD
    U[用户浏览器] --> FE[React + TanStack Router]
    FE --> Q[TanStack Query]
    Q --> SDK[OpenAPI 生成客户端]
    SDK --> API[FastAPI API 路由与认证]
    API --> RULES[生命周期规则]
    API --> CMD[生命周期命令]
    API --> READ[查询与回收站]
    API --> HISTORY[设备历史查询与完整性校验]
    CMD --> DB[(PostgreSQL)]
    READ --> DB
    HISTORY --> DB
    RULES --> CMD
```

API 是应用编程接口，用来让前端提交或读取数据。前端不直接连接数据库，而是通过 FastAPI 提供的 API 完成登录、查询和写入。

## 2. 各层职责

| 层次 | 主要职责 | 对应目录 |
|---|---|---|
| React 前端 | 页面、表单、表格、筛选、权限提示和用户反馈 | `frontend/src/` |
| API 客户端 | 根据 OpenAPI 生成请求与响应类型 | `frontend/src/client/` |
| FastAPI 路由 | 接收请求、认证、权限检查、错误映射和响应返回 | `backend/app/api/` |
| 设备生命周期应用层 | 状态矩阵、命令、查询、请求契约和领域错误 | `backend/app/device_lifecycle/` |
| 设备历史模块 | 不可变快照、字段差异、证据关联、游标查询与摘要验证 | `backend/app/device_history/` |
| 数据模型与查询 | 用户、设备分类、设备、事件和数据库操作 | `backend/app/models.py`、`backend/app/crud.py` |
| 数据库迁移 | 按版本创建和更新数据库结构 | `backend/app/alembic/` |
| PostgreSQL | 持久化用户、设备、分类和追加事件 | Docker 数据库容器 |

## 3. 一次写操作如何完成

以“把设备状态改为维护中”为例：

1. 用户在前端选择目标状态并填写原因；
2. 前端携带登录令牌、当前设备版本和唯一幂等键提交请求；
3. FastAPI 验证登录状态和超级管理员权限；
4. 生命周期规则检查当前状态是否允许转到目标状态；
5. 命令层再次检查版本和幂等键，并在同一数据库事务中更新设备、写入状态事件；
6. 成功时返回新版本；冲突时返回明确错误，前端不会把冲突伪装成成功。

幂等键表示“同一次操作尝试的唯一标识”，用来防止重复点击创建两条结果。当前设备版本用来发现“页面打开的旧数据已经被别人修改”的情况。

## 4. 数据边界

- `Device` 保存当前可见设备和版本；
- `DeviceCategory` 与设备通过关联表表示多对多分类；
- `DeviceStatusEvent` 追加记录已经发生的状态转换；
- `DeviceDeletionCycle` 表示删除和恢复周期；
- `DeviceDeletionEvent` 追加记录删除周期事件。
- `DeviceHistoryRevision`、`DeviceHistoryChange` 和 `DeviceHistoryEvidenceLink` 保存统一历史修订、差异和领域证据关联。

状态事件和删除事件保留详细领域语义；统一历史修订提供完整快照、字段差异和稳定摘要。旧事件缺少完整快照时只作为证据展示。

## 5. 当前边界

当前默认分支包含设备生命周期核心和 M7 设备历史快照。归档、审批、可靠 Outbox、WORM、硬删除后的永久档案、物理硬删除、AI/RAG 和生产部署没有在这个运行结构中实现。
