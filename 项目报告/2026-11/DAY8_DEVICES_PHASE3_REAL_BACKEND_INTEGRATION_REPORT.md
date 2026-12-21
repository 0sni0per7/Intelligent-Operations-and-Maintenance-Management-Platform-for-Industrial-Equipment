# Day 8 Phase 3：Devices 页面真实后端联调验收报告

> 验收日期：2026-11-19
>
> 验收对象：Devices 页面真实后端、真实数据库、真实 API 和浏览器联调。
>
> 最终结论：环境阻塞。PostgreSQL 可以连接，但数据库 schema 为空；FastAPI 启动时无法绑定 `127.0.0.1:8000`。按照“不修改数据库结构、不构造业务数据、不修改环境绕过”的约束，真实 API 和浏览器联调未执行。

## 1. 验收目标和范围

本次只进行验收，不开发功能，不修改业务代码。

计划验收：

- 真实设备和分类列表 API。
- 真实服务端分页。
- 状态、分类、设备编号筛选。
- 分类全量分页读取。
- 真实浏览器中的加载、筛选、分页和权限表现。

实际受环境阻塞，未能完成真实 API 和真实浏览器联调。

## 2. 环境检查结果

执行目录：项目根目录

`D:\work\python\Intelligent Operations and Maintenance Management Platform for Industrial Equipment`

### 2.1 项目启动说明

检查文件：

- `README.md`
- `backend/README.md`
- `frontend/README.md`
- `development.md`
- `compose.yml`
- `compose.override.yml`
- `backend/scripts/prestart.sh`

项目声明的本地开发流程：

1. `docker compose up -d db mailpit`
2. 在 `backend/` 执行 `uv sync`
3. 在 `backend/` 执行 `uv run bash scripts/prestart.sh`
4. 在 `backend/` 执行 `uv run fastapi dev`
5. 在项目根目录执行 `bun run dev`

`backend/scripts/prestart.sh` 实际包含：

- `alembic upgrade head`
- `python app/initial_data.py`

这两步会修改数据库结构并创建初始业务数据，与本次验收约束冲突，因此没有执行。

### 2.2 初始端口状态

执行目录：项目根目录

检查结果：

| 端口 | 用途 | 初始状态 |
|---|---|---|
| 5173 | Vite | 未监听 |
| 8000 | FastAPI | 未监听 |
| 5432 | 主 PostgreSQL | 未监听 |
| 5433 | 旧 `db-test` 容器 | 未监听 |
| 8025 | Mailpit | 未监听 |

初始 HTTP 检查：

- `http://127.0.0.1:8000/api/v1/utils/health-check/`：无法连接，目标计算机拒绝连接。
- `http://127.0.0.1:5173/`：无法连接，目标计算机拒绝连接。

### 2.3 Docker 初始状态

沙箱内访问 Docker API 被拒绝。

在沙箱外只读执行：

```text
docker compose ps
```

结果：

```text
NAME      IMAGE     COMMAND   SERVICE   CREATED   STATUS    PORTS
```

没有当前 Compose 项目正在运行的服务。

另存在一个停止的 `db-test` 容器，映射 `127.0.0.1:5433`。它不属于当前 `compose.yml` 的已声明服务，属于旧的测试辅助容器，本次没有启动或使用。

## 3. 服务启动过程及命令

### 3.1 按 README 启动 DB 和 Mailpit

执行目录：项目根目录

```text
docker compose up -d db mailpit
```

结果：失败。

Mailpit 拉取成功，但启动时无法绑定宿主机 `8025`：

```text
ports are not available
exposing port TCP 0.0.0.0:8025
An attempt was made to access a socket in a way forbidden by its access permissions
```

因此 Compose 中止，PostgreSQL 也被中断启动。

该命令创建了：

- 新的 `app-db-data` 数据卷。
- 停止的 `db` 容器。
- 停止的 `mailpit` 容器。

没有执行删除、清理或数据库重置。

### 3.2 仅启动 PostgreSQL

设备和分类读取不依赖 Mailpit。按同一 Compose 配置继续尝试：

```text
docker compose up -d db
```

结果：成功。

```text
Container ...-db-1 Started
```

随后执行：

```text
docker compose ps db
```

结果：

```text
Up (healthy)
0.0.0.0:5432->5432/tcp
```

### 3.3 数据库连接检查

执行目录：项目根目录

```text
docker compose exec -T db pg_isready -U postgres -d app
```

结果：

```text
/var/run/postgresql:5432 - accepting connections
```

结论：PostgreSQL 服务可连接、健康。

## 4. 数据库 schema 和数据检查

执行目录：项目根目录

只读查询：

```text
docker compose exec -T db psql -U postgres -d app -Atc "SELECT current_database(), current_user; SELECT table_schema || '.' || table_name FROM information_schema.tables WHERE table_schema = 'public' ORDER BY table_name;"
```

结果：

```text
app|postgres
```

除数据库和当前用户外，没有返回任何 `public` schema 表。

进一步只读检查：

```text
docker compose exec -T db psql -U postgres -d app -Atc "SELECT to_regclass('public.alembic_version'), to_regclass('public.device'), to_regclass('public.devicecategory');"
```

结果：

```text
||
```

三个位置均为空，说明：

- 没有 `alembic_version`。
- 没有 `device` 表。
- 没有 `devicecategory` 表。
- 没有用户、设备或分类业务数据。

按照任务约束，没有运行 `prestart.sh`，没有执行 Alembic，也没有构造初始用户或设备数据。

## 5. FastAPI 启动检查

执行目录：`backend/`

使用项目现有 `uv` 环境和 `fastapi dev`，并禁止字节码写入：

```text
$env:PYTHONDONTWRITEBYTECODE='1'
uv run --no-sync fastapi dev --host 127.0.0.1 --port 8000
```

结果：

- FastAPI 进入开发模式。
- 使用入口 `app.main:app`。
- 在监听 `127.0.0.1:8000` 时失败：

```text
[WinError 10013] 以一种访问权限不允许的方式做了一个访问套接字的尝试。
```

因此 FastAPI 未能完成监听，健康检查接口不能访问。

没有改用其他端口，也没有修改 Windows、Docker 或项目配置来绕过权限问题。

## 6. 真实 API 验证记录

由于 FastAPI 未监听，以下真实请求均无法执行：

- 登录并获取认证 Token。
- `GET /api/v1/devices/`。
- `GET /api/v1/device-categories/`。
- 分页、筛选、编号和分类组合查询。

同时，即使修改端口使 FastAPI 启动，数据库也没有用户、设备、分类表，真实查询仍会失败。

因此本报告没有设备 API 的实际响应结构、`data`、`count`、请求参数或响应摘要。

不得根据静态代码分析将这些项目判定为真实联调通过。

## 7. 分页和筛选验证记录

| 验收项 | 状态 | 原因 |
|---|---|---|
| 第一页数据 | 未验证 | FastAPI 未监听，数据库无表 |
| `skip` / `limit` 翻页 | 未验证 | 无真实 API |
| page size 切换 | 未验证 | 无真实 API |
| 后端 `count` 驱动分页 | 未验证 | 无真实 API |
| 状态筛选 | 未验证 | 无真实 API |
| 分类筛选 | 未验证 | 无真实 API |
| 状态与分类组合 | 未验证 | 无真实 API |
| 设备编号精确匹配 | 未验证 | 无真实 API |
| 设备编号前后空格 | 未验证 | 无真实 API |
| 清空筛选恢复完整列表 | 未验证 | 无真实 API |

## 8. 分类全量加载验证记录

| 验收项 | 状态 | 原因 |
|---|---|---|
| 分类接口正常 | 未验证 | FastAPI 未监听 |
| 分类响应 `count` | 未验证 | 无真实响应 |
| 前端读取全部分类 | 未验证 | 无真实分类数据 |
| 分类超过 100 条时继续分页 | 未验证 | 数据库无分类表和数据 |
| 分类失败不影响其他筛选 | 未验证 | 无法建立真实后端会话 |

不能声称真实环境已验证超过 100 个分类。

## 9. 浏览器联调记录

本阶段没有执行真实后端浏览器联调。

原因：

- 后端 `8000` 端口监听失败。
- 数据库 schema 为空。
- 没有可认证用户和设备/分类数据。
- 不允许构造业务数据或运行迁移。

此前 Phase 3 的模拟 API 浏览器验证仍然只能作为前端交互测试证据，不能替代本报告中的真实后端验收。

## 10. 未验证项及原因

### 10.1 环境阻塞

- FastAPI 启动和健康检查。
- 真实设备 API。
- 真实分类 API。
- 真实数据库分页和筛选。

### 10.2 未验证

- 设备列表 `data/count`。
- 第一页与后续页。
- page size 修改。
- 状态筛选。
- 分类筛选。
- 筛选组合。
- 设备编号精确匹配及空格处理。
- 分类全量分页。
- 真实浏览器加载、错误、空态和权限差异。

## 11. 发现的问题及风险

### 11.1 主数据库未初始化

本次 Compose 创建的数据卷是空的。按现有 README，初始化需要执行 `prestart.sh`，但该脚本会运行迁移并创建初始用户，与本次约束直接冲突。

风险：没有新环境配置或明确授权，后续仍无法进行真实 API 验收。

### 11.2 FastAPI 无法绑定 8000

已有 `uv` 环境能够加载 FastAPI，但 Windows 拒绝绑定 `127.0.0.1:8000`。

风险：需要检查端口排除策略、代理软件或其他系统级限制。本次没有修改环境。

### 11.3 Mailpit 无法绑定 8025

按 README 启动 Mailpit 时，宿主机 `8025` 同样被系统拒绝。

该服务不是设备读取的硬依赖，但会影响完整 Compose 开发栈和邮件相关端到端测试。

### 11.4 旧 db-test 未使用

存在一个停止的 `db-test` 容器和 `5433` 端口映射，但当前 Compose 配置没有声明该服务，启动方式未被项目 README 记录。本次没有启动或使用它，避免自行设计旁路方案。

未发现可以基于真实 API 响应确认的业务代码问题，因为真实 API 尚未被调用。

## 12. 最终验收结论

| 验收项 | 状态 | 依据 |
|---|---|---|
| 真实后端成功启动 | 未通过 | FastAPI 绑定 `127.0.0.1:8000` 返回 `WinError 10013` |
| 真实数据库连接 | 通过，仅限连接 | `pg_isready` 返回 accepting connections |
| 数据库 schema/业务数据可用 | 环境阻塞 | `public` schema 无表，关键表均为空 |
| 设备列表 API | 未验证 | 后端未监听 |
| 服务端分页 | 未验证 | 后端未监听 |
| 状态和分类筛选 | 未验证 | 后端未监听且无业务数据 |
| 设备编号精确匹配 | 未验证 | 后端未监听 |
| 分类全量加载 | 未验证 | 无分类表和数据 |
| 真实浏览器联调 | 未验证 | 后端、认证和业务数据均不可用 |

总体状态：

```text
环境阻塞
```

## 13. 文件修改与恢复状态

本次验收除新增本报告外，没有修改：

- 业务代码。
- 测试代码。
- 前后端配置。
- `.env` 文件。
- 数据库 schema。
- 迁移文件。
- 依赖配置。

没有执行任何 Git 写操作。

运行状态恢复：

- 验收结束时 `5173`、`8000`、`5432`、`8025` 均未监听。
- 本次启动的 PostgreSQL 容器已停止。
- 容器和数据卷未删除，避免破坏环境。
- Mailpit 容器已创建但未成功启动。

## 14. 下一步建议

不建议直接进入设备创建、编辑、删除阶段。

建议下一步先由项目负责人选择并授权一种真实联调环境：

1. 提供一个已经初始化并有设备/分类数据的开发数据库，然后重新执行本验收。
2. 明确允许在隔离开发环境中运行既有 `prestart.sh`。
3. 修复 Windows 对本机 `8000` 和 `8025` 的端口绑定限制。

在真实 API 和真实浏览器验证完成前，不应将 Phase 3 判定为真实后端联调通过。

## 15. 复检记录

复核日期：2026-11-19

执行目录：项目根目录

`D:\work\python\Intelligent Operations and Maintenance Management Platform for Industrial Equipment`

### 15.1 初始状态复核

重新检查时：

- `5173`、`8000`、`5432`、`5433`、`8025` 均未监听。
- 主 PostgreSQL 容器处于 `Exited (0)`。
- Mailpit 容器仍为 `Created`，未启动。
- FastAPI 和 Vite 健康地址均无法连接。

### 15.2 数据库再次复核

重新启动既有 PostgreSQL：

```text
docker compose up -d db
```

容器重新进入：

```text
Up (healthy)
```

只读查询结果：

```text
public_tables=0
alembic_version=null
device=null
devicecategory=null
```

复检再次确认数据库可以连接，但没有任何业务表或可验收数据。

### 15.3 FastAPI 再次复核

使用相同既有命令重新启动：

```text
$env:PYTHONDONTWRITEBYTECODE='1'
uv run --no-sync fastapi dev --host 127.0.0.1 --port 8000
```

结果仍在监听阶段失败：

```text
[WinError 10013] 以一种访问权限不允许的方式做了一个访问套接字的尝试。
```

### 15.4 端口权限根因

只读执行：

```text
netsh interface ipv4 show excludedportrange protocol=tcp
```

发现 Windows 保留 TCP 范围包含：

```text
7971-8070
```

该范围同时包含：

- 后端端口 `8000`
- Mailpit 端口 `8025`

这解释了为什么两个端口没有现有监听进程，应用仍无法绑定。没有修改 Windows 端口排除策略或改用其他端口绕过。

### 15.5 复检恢复状态

复核结束后重新停止本次启动的 PostgreSQL：

```text
docker compose stop db
```

没有删除容器、数据卷或数据，没有执行数据库迁移、初始数据脚本或 Git 写操作。

### 15.6 复检结论

复检结论与首次验收一致：

```text
环境阻塞
```

真实 API 和真实浏览器联调仍无法执行。根因已经进一步明确为：

1. 开发数据库未初始化。
2. Windows 保留 TCP 范围覆盖 `8000` 和 `8025`。
