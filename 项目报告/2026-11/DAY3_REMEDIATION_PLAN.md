# Day 3 工程基线整改方案

## 文档信息

| 项目 | 内容 |
|---|---|
| 项目 | 工业设备智能运维管理平台 |
| 日期 | 2026-11-10 |
| 当前分支 | `master` |
| 当前 HEAD | `aabb90126964a164e02aff39e7c385bb0598236d` |
| 文档状态 | 方案制定，尚未实施整改 |
| 本次限制 | 只读分析；只生成本文件；未运行 Pytest、Docker、数据库迁移或 Git 写操作 |

## 资料读取记录

| 资料 | 实际路径 | 读取状态 |
|---|---|---|
| Day 1 项目架构分析报告 | `项目报告/工业设备智能运维平台项目分析报告.docx` | 已找到并读取 |
| Day 2 安全审查报告 | `项目报告/工业设备智能运维管理平台_Day2项目报告.docx` | 已找到并读取 |
| 当前 AGENTS.md | 项目根目录及子目录搜索 | 未找到 |
| Git 状态和分支 | 当前仓库 | 已检查 |
| 目录和配置文件 | 当前仓库 | 已检查 |

两份报告位于项目内的 `项目报告/` 子目录，不在项目根目录。整改方案以当前仓库实际配置和代码为准；报告用于确认历史和优先级。

## 1. 项目当前状态

### 1.1 架构概况

当前仓库是 FastAPI 全栈模板的二次开发基线，主要结构如下：

```text
backend/
  app/
    api/routes/         登录、用户、Item、工具、开发私有路由
    core/               配置、数据库 Engine、JWT 和密码
    alembic/            数据库迁移
    models.py           User、Item 和 API Schema
    main.py             FastAPI 应用入口
  tests/                Pytest 测试和共享 fixture
  scripts/              预启动、测试和代码检查脚本
frontend/
  src/routes/           TanStack Router 页面
  src/components/       业务组件和 shadcn UI
  src/client/           OpenAPI 自动生成客户端
  tests/                Playwright E2E
packages/react-email/    邮件模板源码
scripts/                客户端生成和全栈测试脚本
.github/workflows/      CI、E2E、Docker 和部署
项目报告/               Day 1 与 Day 2 Word 报告
```

后端使用 SQLModel、SQLAlchemy、Psycopg 和 Alembic；前端使用 React、TypeScript、Vite、TanStack Router/Query 和生成的 Axios 客户端。生产构建将前端输出到 `backend/app/frontend`，由 FastAPI 同域提供。

### 1.2 Git 当前状态

```text
branch: master
HEAD:   aabb90126964a164e02aff39e7c385bb0598236d
remote: master...origin/master
staged: empty
```

当前未提交状态：

| 类型 | 路径 | 判断 |
|---|---|---|
| 已修改 | `.vscode/launch.json` | 增加了 Windows 专用 `.venv/Scripts/python.exe` 路径 |
| 未跟踪 | `.idea/` | JetBrains 本地配置，不应该纳入团队源码 |
| 未跟踪 | `项目报告/` | 报告资料，需要单独决定归档方式 |
| 忽略 | `.vscode/settings.json` | 已被 `.vscode/*` 忽略，适合作为本地 IDE 配置 |

当前没有 staged 文件，也没有未完成 merge 或 rebase 迹象。由于工作区不干净，当前提交不能直接作为正式开发基线。

### 1.3 现有安全控制

- `backend/app/core/config.py` 会检查默认密钥，非 development 环境下拒绝明显占位密钥。
- CORS 只允许配置的 `FRONTEND_HOST`，没有使用通配来源。
- private 路由仅在 `FASTAPI_ENV=development` 时注册。
- 部署工作流从 GitHub Secrets 注入生产密钥。
- `.fastapicloudignore` 已排除根 `.env`。
- 当前 `.env` 中直接命名的敏感字段呈占位符或变量派生状态。
- 历史启发式检查没有发现明显的非占位符 `SECRET_KEY`、超级管理员密码或数据库密码直接值。

这些控制降低了当前风险，但不能解决环境文件被跟踪、测试使用开发库和 Adminer 公开路由等问题。

## 2. 五项整改任务

## 2.1 Git 工作区整理

### 当前问题

| 风险 | 当前事实 |
|---|---|
| 敏感文件跟踪 | `.env` 和 `frontend/.env` 都在 `git ls-files` 中 |
| 历史暴露面 | 根 `.env` 出现在 24 次历史提交中，`frontend/.env` 出现在 6 次历史提交中 |
| 忽略规则不足 | 根 `.gitignore` 未覆盖 `.env`、`.env.*`、`.venv/`、`.idea/`、证书、私钥和 `~$*` 临时文件 |
| IDE 配置混杂 | `.vscode/launch.json` 已跟踪且有本地修改；`.vscode/settings.json` 被忽略；`.idea/` 未跟踪且未忽略 |
| 本地路径不可移植 | `launch.json` 当前修改绑定了 Windows 专用 `${workspaceFolder}/.venv/Scripts/python.exe` |
| 报告未归档 | `项目报告/` 整体未跟踪，无法区分正式资料和临时文件 |

### 推荐方案

一次性完成以下策略，但按独立提交拆分：

| 决策 | 建议 |
|---|---|
| `.env`/环境文件 | 停止跟踪 `.env` 和 `frontend/.env`，保留本地工作副本；只跟踪 `.env.example` |
| `.idea/` | 添加到 `.gitignore`，不纳入团队版本管理 |
| `.vscode/extensions.json` | 保留跟踪，属于团队推荐扩展 |
| `.vscode/launch.json` | 改为不绑定平台路径的调试配置；若无法通用，则只作为本地配置 |
| `.vscode/settings.json` | 继续本地忽略，不提交个人解释器和工作区设置 |
| `.agents/` 和 `.claude/` | 当前已跟踪，继续作为项目级 Agent 技能；不得混入凭据 |
| `项目报告/` | 建议移动到 `docs/reports/` 后单独提交；不提交 `~$*` 临时文件 |
| `node_modules/`、`.venv/`、构建产物 | 保持忽略，避免二进制和依赖内容进入 Git |

建议补充的 `.gitignore` 规则：

```gitignore
.env
.env.*
!.env.example
.venv/
**/.venv/
.idea/
~$*
*.pem
*.key
*.p12
*.pfx
*.crt
credentials/
secrets/
```

不要用忽略规则掩盖已经跟踪的文件。添加规则后，需要在审批通过时使用：

```text
git rm --cached .env frontend/.env
```

该命令只停止 Git 跟踪，不删除本地文件。历史清理、强制推送和密钥轮换属于人工审批操作，不在本次执行。

### 验收标准

- `git status --short` 只显示预期的整改文件，不再包含 `.idea/` 和临时锁文件。
- `git ls-files .env frontend/.env` 没有输出。
- `git check-ignore -v .env frontend/.env .idea .venv` 能命中规则。
- `项目报告/` 的报告或不含报告的归档策略有明确记录。
- `launch.json` 不再依赖某个操作系统专属的虚拟环境路径，或明确保留为本地修改。
- 不提交 `.idea/`、`.vscode/settings.json`、`~$*` 和本地虚拟环境。

### 人工审批

- 是否停止跟踪根 `.env` 和 `frontend/.env`。
- 是否将 `项目报告/` 迁入 `docs/reports/`。
- 是否允许提交 Windows 专用调试配置，或改为通用配置。
- 任何提交、push、历史清理和密钥轮换。

## 2.2 AGENTS.md 建立

### 当前问题

项目根目录没有 `AGENTS.md`。现有 `.agents/` 和 `.claude/` 目录是工具技能，不是项目级开发规范。没有规范时，Agent 无法稳定判断：

- 哪些文件可以自主修改。
- 哪些改动必须先得到审批。
- 哪些文件只能通过生成器更新。
- 何时可以运行测试、迁移或修改数据库。
- 如何提交验证证据和交付报告。

### 推荐 AGENTS.md 结构

```markdown
# AGENTS.md

## 1. 项目目标与当前阶段
## 2. 架构概览与目录职责
## 3. 标准开发环境和命令
## 4. Agent 可自主修改范围
## 5. 必须审批的修改
## 6. 禁止擅自修改的内容
## 7. 数据库与迁移规则
## 8. 测试数据库和测试执行规则
## 9. API 契约与 OpenAPI 客户端生成
## 10. 安全与认证不变量
## 11. 修改前计划模板
## 12. 代码审查和验收流程
## 13. 提交、报告和已知风险
```

### 修改权限建议

| 级别 | 范围 | 规则 |
|---|---|---|
| 可自主修改 | 新增领域路由、CRUD、业务组件、页面、测试和文档 | 必须保持现有模式，修改范围可解释 |
| 需要审批 | 共享模型、`api/main.py`、认证依赖、配置、Compose、CI、依赖和锁文件 | 先提交影响分析、迁移方案和验证计划 |
| 只能生成 | `frontend/src/client/**/*.gen.ts`、`frontend/src/routeTree.gen.ts`、`backend/app/email-templates/*.html` | 使用生成器或项目脚本，不手工编辑 |
| 禁止擅自修改 | `.env` 实际值、`.git/`、`.venv/`、`.idea/`、生产数据库、真实密钥、临时 Office 锁文件 | 必须由用户明确授权，且不得输出秘密 |

### 强制流程

1. **修改前计划**：说明目标、影响文件、API/数据库/权限影响、测试方式和回滚方式。
2. **实现**：只修改批准范围；API 变更后重新生成客户端。
3. **测试**：只能使用隔离测试数据库；不得运行会触碰开发库的测试。
4. **静态检查**：运行 Ruff、类型检查和必要的配置检查。
5. **代码审查**：检查 diff、迁移可逆性、秘密泄漏、权限边界和生成文件。
6. **验收报告**：列出实际命令、测试数据库名称、结果、未覆盖风险和人工确认项。

### 验收标准

- 根目录存在 `AGENTS.md`，且适用于后端、前端和基础设施。
- 规范明确列出允许、需审批和禁止修改的文件。
- 规范要求修改前计划和修改后验证证据。
- 规范不包含任何真实密钥、密码或 Token。
- 新增 Agent 会话能够仅依赖 `AGENTS.md` 判断修改边界。

### 人工审批

- `AGENTS.md` 的最终措辞。
- 是否允许 Agent 自动修改生成文件、依赖锁文件和 Compose。
- 是否要求每个任务都创建分支和独立提交。

## 2.3 测试数据库隔离

### 当前问题

当前测试数据库链路如下：

```text
.env
  -> Settings.DATABASE_URL
  -> backend/app/core/db.py 的全局 engine
  -> backend/tests/conftest.py 的 session 级 fixture
  -> 测试结束删除全部 Item 和 User
```

关键事实：

- `backend/app/core/config.py` 从根 `.env` 读取 `DATABASE_URL`。
- `backend/app/core/db.py` 在模块导入时立即创建全局 Engine。
- `backend/tests/conftest.py` 直接导入该 Engine。
- `backend/scripts/test.sh` 只设置 `FASTAPI_ENV=development`，没有设置测试数据库 URL。
- fixture 的 teardown 执行无条件 `delete(Item)`、`delete(User)`，随后 `commit()`。
- 现有 CRUD 和路由内部存在显式 commit。
- 没有发现 FastAPI 的 `dependency_overrides` 测试隔离。

因此，本地执行 Pytest 会连接开发库、写入测试数据，并在结束时清空全部同类记录。CI 使用一次性数据库容器时风险较低，但本地开发库存在不可恢复的数据损失风险。

### 推荐方案

| 层次 | 方案 |
|---|---|
| 配置 | 新增测试专用 `TEST_DATABASE_URL`，不加入生产运行时必填设置 |
| 导入顺序 | 在导入 `app.core.config`、`app.core.db` 和 `app.main` 之前覆盖测试数据库环境 |
| 安全断言 | 测试库名称必须包含 `_test`；拒绝与开发/生产 URL 的 host、port、database 三元组相同 |
| 建库 | 使用独立 PostgreSQL 数据库或独立测试容器；迁移只针对测试库执行 |
| 事务 | 每个测试使用外层事务，SQLAlchemy `join_transaction_mode="create_savepoint"` |
| 依赖覆盖 | 覆盖 FastAPI `get_db`，让 API 测试和直接 Session 测试共用同一隔离事务 |
| 清理 | 测试结束回滚外层事务，不执行全表 delete |
| E2E | Playwright 使用独立数据库容器或一次性数据库，不连接开发库 |

推荐的最小启动顺序：

```text
1. 测试入口读取 TEST_DATABASE_URL
2. 校验数据库名和安全边界
3. 设置进程环境中的 DATABASE_URL
4. 再导入 Settings、Engine、app 和模型
5. 对测试库执行迁移
6. 启动测试事务并覆盖 get_db
7. 测试完成后 rollback
```

Pytest fixture 必须让显式 `session.commit()` 在 SAVEPOINT 内完成，否则现有 CRUD 的提交操作仍可能穿透到外层事务。该行为需要单独测试。

### 验收标准

- 未设置 `TEST_DATABASE_URL` 时测试启动失败，且错误信息不包含凭据。
- `TEST_DATABASE_URL` 与开发库指向同一数据库时测试启动失败。
- 测试过程中创建的用户、Item 和密码修改在测试结束后不可见。
- 测试前后开发库记录数量不变。
- 仓库中不再存在无条件 `delete(User)` 和无条件 `delete(Item)` 的测试清理。
- 登录、用户 CRUD、密码更新、Item CRUD 和权限错误路径均在测试库运行。
- CI 使用一次性 PostgreSQL 服务，显式传入测试 URL，结束销毁容器。

### 人工审批

- 新增测试数据库服务和环境变量。
- 修改 `backend/tests/conftest.py`、`backend/app/core/db.py` 和测试脚本。
- 是否采用独立测试容器，还是在同一 PostgreSQL 容器中创建独立数据库。
- 任何迁移执行和测试执行。

## 2.4 Adminer 与环境变量安全

### 当前问题

| 风险 | 当前事实 |
|---|---|
| Adminer 公开生产入口 | `compose.deploy.yml` 给 Adminer 增加 HTTPS 子域名和 Let's Encrypt 证书，但没有认证中间件 |
| Adminer 进入基础配置 | `compose.yml` 直接定义 Adminer，默认 HTTP 路由也会挂载 |
| 开发端口暴露 | `compose.override.yml` 将 PostgreSQL `5432` 和 Adminer `8080` 绑定到所有网卡 |
| 环境文件跟踪 | `.env`、`frontend/.env` 被 Git 跟踪 |
| 开发生产混合 | 根 `.env` 是 development；Compose 生产仍自动读取根 `.env` 做变量插值 |
| 环境枚举不完整 | `FASTAPI_ENV` 只接受 development 或未设置，没有显式 test/production |
| 数据库权限过大 | 自托管 Compose 的 `DATABASE_URL` 使用 PostgreSQL `postgres` 用户 |
| 镜像不可复现 | Adminer 镜像没有固定版本或 digest |

当前直接敏感字段呈占位符状态，历史启发式检查未发现明显的非占位符直接值。该结论不能替代完整 secret scan；如果发现曾经提交过真实值，或 `.env` 曾被分发，必须轮换相关密钥。

### 推荐方案

1. 从 `compose.yml` 和 `compose.deploy.yml` 移除 Adminer。
2. 将 Adminer 放到独立的 `compose.adminer.yml` 或 Compose `profiles: ["adminer"]` 中。
3. 开发环境只绑定 `127.0.0.1:8080:8080`，PostgreSQL 只绑定 `127.0.0.1:5432:5432`。
4. 如果生产必须保留数据库管理界面，必须经过 VPN、堡垒机或 IP allowlist，并增加认证中间件。
5. 固定 Adminer 镜像版本或 digest。
6. 建立 `.env.example`，只包含变量名、说明和占位符，不含真实值。
7. 对根 `.env` 和 `frontend/.env` 执行停止跟踪；本地文件保留。
8. 使用 `gitleaks` 或其他 secret scanner 扫描完整 Git 历史。
9. `FASTAPI_ENV` 改为 `development/test/production` 三态；production 缺少关键变量时 fail closed。
10. 创建独立应用数据库角色和迁移角色，应用运行账号不使用 postgres 超级用户。

### 建议的 `.env.example`

```dotenv
# 应用名称
PROJECT_NAME=

# 必填，由本地或部署密钥管理系统提供
SECRET_KEY=
FIRST_SUPERUSER=
FIRST_SUPERUSER_PASSWORD=

# 数据库
DATABASE_URL=
POSTGRES_PASSWORD=

# 邮件
SMTP_HOST=
SMTP_PORT=
SMTP_TLS=
SMTP_USER=
SMTP_PASSWORD=
EMAILS_FROM_EMAIL=

# 前端和可观测性
FRONTEND_HOST=
SENTRY_DSN=
```

前端示例只保留非秘密变量：

```dotenv
VITE_API_URL=
MAILPIT_HOST=
```

### 密钥轮换判断

- 当前仓库直接敏感字段呈占位符状态，未发现明确的非占位符直接值，因此不能仅凭当前文件证明已经泄露。
- 历史中 `.env` 被多次提交，必须做完整 secret scan。
- 若扫描发现真实值、曾将本地 `.env` 分享给他人，或生产部署曾使用这些值，立即轮换 `SECRET_KEY`、数据库密码、超级管理员密码和邮件凭据。
- 即使没有发现真实值，也建议在生产首次部署前生成全新密钥，并禁止开发密钥进入生产。

### 验收标准

- 生产 Compose 不包含 Adminer 服务和公开路由。
- 开发 Adminer 只有在明确启用 profile 时运行，并绑定 `127.0.0.1`。
- `.env.example` 被跟踪，所有占位值不包含真实凭据。
- `.env` 和 `frontend/.env` 不再被 Git 跟踪，本地副本可用。
- secret scan 对当前 HEAD 和历史全部通过，或发现项有明确的轮换记录。
- 生产启动不会回退到开发 `.env`。
- 应用数据库连接使用最小权限角色。

### 人工审批

- 从生产 Compose 删除 Adminer。
- 是否保留开发 Adminer，以及是否改为 profile。
- 停止跟踪环境文件和修改 `.dockerignore`。
- 创建数据库角色、执行迁移及任何凭据轮换。
- 修改 CI Secrets、部署变量和 Compose 配置文件。

## 2.5 后续整改验收

| 验收对象 | 验收方式 | 通过标准 |
|---|---|---|
| Git 基线 | `git status`、`git ls-files`、`git check-ignore` | 工作区干净；环境文件不再被跟踪；忽略规则有效 |
| AGENTS 规范 | 人工审阅和 Agent 试运行 | 能明确判断可改、需审批和禁止修改范围 |
| 测试数据库 | Pytest（获批准后）和数据库记录前后对比 | 测试不触达开发库，数据全部回滚 |
| Adminer | Compose 配置检查和网络绑定检查 | 生产无管理入口；开发只在本机可访问 |
| 环境变量 | `.env.example` 审阅和 secret scan | 无真实凭据；生产配置来源明确 |
| API 契约 | 生成客户端和前端构建 | OpenAPI 变化后生成文件与前端一致 |
| 代码质量 | Ruff、类型检查、后端测试、Playwright | 在隔离环境中有可复现结果 |
| 交付报告 | 每次任务结束的记录 | 包含命令、结果、风险和未覆盖项 |

## 3. 风险等级汇总

### P0

| 编号 | 问题 | 涉及文件 | 影响 |
|---|---|---|---|
| P0-1 | 测试直接使用开发数据库并清空 User/Item | `backend/tests/conftest.py`、`backend/app/core/config.py`、`backend/app/core/db.py`、`backend/scripts/test.sh` | 本地测试可造成不可恢复的数据损失 |
| P0-2 | 生产 Compose 暴露无认证 Adminer | `compose.yml`、`compose.deploy.yml` | 数据库管理登录页暴露到公网，增加凭据攻击和横向移动风险 |

### P1

| 编号 | 问题 | 涉及文件 | 影响 |
|---|---|---|---|
| P1-1 | `.env` 和 `frontend/.env` 被长期跟踪 | `.env`、`frontend/.env`、`.gitignore` | 真实密钥容易进入 Git 历史 |
| P1-2 | 开发与生产配置来源混用 | `.env`、`compose.override.yml`、`compose.deploy.yml`、`backend/app/core/config.py` | 缺省变量可能回退到本地值 |
| P1-3 | 应用使用 PostgreSQL 超级用户 | `compose.yml` | 应用被攻破后可控制整个数据库 |
| P1-4 | 公开注册默认创建有效用户 | `backend/app/api/routes/users.py`、`backend/app/models.py` | 外部人员可获得登录能力 |
| P1-5 | 长期 JWT 存于 localStorage | `frontend/src/hooks/useAuth.ts`、`frontend/src/main.tsx`、`backend/app/core/config.py` | XSS 可读取长期 Token，缺少撤销机制 |

### P2

| 编号 | 问题 | 涉及文件 | 影响 |
|---|---|---|---|
| P2-1 | `.dockerignore` 未排除环境文件和证书 | `.dockerignore` | 未来扩大 COPY 时可能把秘密带入构建上下文 |
| P2-2 | 开发端口绑定所有网卡 | `compose.override.yml` | 局域网其他设备可能访问开发数据库和管理界面 |
| P2-3 | `.idea/`、报告目录和平台专用调试配置未整理 | `.idea/`、`项目报告/`、`.vscode/launch.json` | 基线提交可能混入个人配置或不可移植路径 |
| P2-4 | 缺少 AGENTS.md 和 .env.example | 项目根目录 | 修改边界和配置模板不统一 |

## 4. 建议的安全提交方案

整改执行时建议从当前 HEAD 创建独立分支：

```text
codex/day3-baseline-remediation
```

不要把所有整改放入一个提交。建议按以下顺序拆分：

1. `docs(agents): add project agent rules`
2. `chore(repo): add safe ignore patterns and archive reports`
3. `chore(env): stop tracking local environment files`
4. `test(db): isolate test database and rollback test transactions`
5. `security(compose): restrict adminer to local development`
6. `security(config): separate environment modes and document secret injection`
7. `security(db): introduce least-privilege application role`
8. `ci(security): add secret scanning and configuration checks`

提交前要求：

- `git diff --check` 通过。
- diff 中不存在真实密钥、密码、Token 或私钥。
- 不提交 `.env`、`.venv`、`.idea`、`node_modules`、临时锁文件或生成缓存。
- 测试数据库相关提交不能包含开发库连接信息。
- 部署相关提交不能移除已有监控或健康检查控制。

## 5. 建议的整改执行顺序

| 顺序 | 批次 | 目标 | 前置条件 |
|---|---|---|---|
| 0 | 人工确认 | 确认范围、分支、报告归档和审批边界 | 项目负责人批准 |
| 1 | AGENTS 与工作区 | 建立规范和干净基线 | 确认 `.vscode` 与报告保留策略 |
| 2 | P0 测试库 | 阻止测试连接和删除开发库 | 确认独立测试数据库位置 |
| 3 | P0 Adminer | 移除生产暴露，限制开发入口 | 确认运维是否依赖 Adminer |
| 4 | P1 环境文件 | 停止跟踪、建立 `.env.example`、扫描历史 | 确认本地副本和轮换策略 |
| 5 | P1 数据库权限 | 创建应用角色和迁移角色 | 确认迁移窗口和回滚方式 |
| 6 | P1 账户与令牌 | 控制注册、缩短令牌寿命、建立撤销策略 | 需要产品和安全共同确认 |
| 7 | P2 收尾 | 收口端口绑定、Docker 上下文和基线文档 | P0/P1 验收通过 |

## 6. 需要人工审批的操作

以下操作不得由 Agent 在未确认时自动执行：

1. `git rm --cached .env frontend/.env`。
2. 修改 `.gitignore`、`.dockerignore` 和 `.vscode` 的提交策略。
3. 生成或提交 `AGENTS.md` 以外的项目规范文件。
4. 创建、删除或重置测试数据库。
5. 修改 `backend/tests/conftest.py`、数据库 Engine、Alembic 配置和测试脚本。
6. 删除或迁移 Adminer、PostgreSQL 端口和 Traefik 路由。
7. 创建、修改或回收数据库角色、密码和密钥。
8. 修改 `.github/workflows`、Docker 镜像版本和部署变量。
9. 执行任何 Git commit、push、reset、clean、历史重写或强制推送。
10. 运行 Pytest、Docker Compose 或数据库迁移，直到 P0 整改方案获批并完成环境隔离。

## 7. 目前最需要优先处理的三个问题

1. **P0-1 测试数据库风险**：测试使用开发 `DATABASE_URL`，并在结束时删除全部 `User` 和 `Item`。这会造成无法接受的数据损失。
2. **P0-2 Adminer 生产暴露**：Adminer 被基础配置自动纳入，并在生产 Compose 中公开到 HTTPS 子域名，没有认证中间件。
3. **P1-1 环境文件与秘密治理**：`.env` 和 `frontend/.env` 被跟踪，根配置还会参与生产 Compose 插值。需要停止跟踪、建立 `.env.example`、执行历史 secret scan，并按结果决定是否轮换。

## 8. 当前结论

当前项目还没有满足“可以安全开始多人、多 Agent 持续开发”的工程基线。最合理的下一步不是先做业务功能，而是先完成测试数据隔离和 Adminer 下线，再处理环境文件、数据库最小权限和 Agent 规范。

本文件只制定方案，不执行整改。所有修改、测试、Docker、数据库和 Git 操作均等待项目负责人确认。
