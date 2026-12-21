# Day 4 收尾阶段只读审查报告

## 文档信息

| 项目 | 内容 |
|---|---|
| 项目 | 工业设备智能运维管理平台 |
| 阶段 | Day 4 收尾只读审查 |
| 日期 | 2026-11-10 |
| 当前分支 | `master` |
| 当前 HEAD | `aabb90126964a164e02aff39e7c385bb0598236d` |
| 审查方式 | 只读检查文件、Git 状态和 CI 配置 |
| 未执行 | Docker、Alembic、Pytest、数据库连接、Git 写操作 |

## 0. 审查结论

Day 4 的测试数据库隔离和邮件模板编码修复已经通过运行时测试：

- 60 个测试全部通过。
- 整体覆盖率为 92%。
- 邮件模板 UTF-8 问题已修复。
- 测试数据库容器配置使用 `127.0.0.1:5433/app_test`。
- 本地 `.env.test` 已被 Git 忽略，示例模板未被误忽略。
- `backend/htmlcov/` 和 `backend/.coverage` 已被后端 `.gitignore` 忽略。

但 Day 4 仍有两个 P1 收尾缺口：

1. 根 `.dockerignore` 没有排除 `backend/.env.test`。
2. `.github/workflows/test-backend.yml` 仍使用开发数据库 `app`、端口 `5432` 和开发 `prestart.sh`，没有注入测试数据库 Secret。

结论：暂不允许进入 Day 5。完成这两个 P1 收尾项后可以放行。

## 1. `.dockerignore` 检查

### 当前状态

根 `.dockerignore` 当前包含：

```text
.git
**/__pycache__
**/.venv
backend/htmlcov
frontend/blob-report
frontend/dist
frontend/node_modules
frontend/playwright-report
frontend/test-results
node_modules
```

未包含：

```text
backend/.env.test
```

### 风险分析

当前 `backend/Dockerfile` 没有直接 COPY `backend/.env.test`，因此最终镜像通常不会包含该文件。

但是 Docker Build Context 以项目根目录为范围，`backend/.env.test` 可能进入：

- Docker 构建上下文传输。
- BuildKit 缓存输入。
- 远程 Docker Builder 的传输范围。

当前本地 `backend/.env.test` 已存在且包含测试密码，因此这是 P1 风险。

### 风险等级

P1。

### 必须修改文件

```text
.dockerignore
```

### 推荐修改方案

在根 `.dockerignore` 增加：

```dockerignore
backend/.env.test
```

建议同时考虑：

```dockerignore
.env
frontend/.env
```

但后两项涉及现有开发配置策略，应在单独安全整改中确认，不与本次测试编码修复混在一起。

## 2. `.github/workflows/test-backend.yml` 数据库配置

### 当前状态

当前 CI 的关键步骤：

```text
docker compose up -d --wait db mailpit
uv run bash scripts/prestart.sh
uv run bash scripts/tests-start.sh "Coverage for <sha>"
```

配置特征：

| 检查项 | 当前结果 |
|---|---|
| 启动数据库服务 | `db` |
| 数据库 | `app` |
| 宿主机端口 | `5432` |
| 使用开发 prestart | 是 |
| 使用 `db-test` | 否 |
| 使用 `app_test` | 否 |
| 使用端口 `5433` | 否 |
| 注入 `TEST_DATABASE_URL` | 否 |
| 注入 `TEST_POSTGRES_PASSWORD` | 否 |

### 风险分析

`backend/scripts/tests-start.sh` 现在调用 `backend/scripts/test.sh`，最终进入：

```text
backend/scripts/run_isolated_tests.py
```

新的隔离入口要求：

- `backend/.env.test` 或环境中的 `TEST_DATABASE_URL`。
- 数据库身份精确为 `127.0.0.1:5433/app_test`。
- 不依赖开发 `db/app:5432`。

当前 CI 不提供这些条件，因此会在测试入口的 URL 校验阶段安全失败，不会回退到开发库。

现有 CI 还先对开发数据库执行 `prestart.sh`，与新入口自行迁移 `app_test` 的流程不一致。

### 风险等级

P1。

### 必须修改文件

```text
.github/workflows/test-backend.yml
```

## 3. CI 是否能正确使用 app_test、5433 和 Secret

### 当前状态

不能。

当前 `test-backend.yml` 没有：

- `TEST_DATABASE_URL` 环境变量。
- `TEST_POSTGRES_PASSWORD` Secret 注入。
- `compose.test.yml` 启动步骤。
- 针对 `app_test` 的迁移流程。
- `--env-file backend/.env.test` 参数。

### 推荐 CI 流程

仅提出建议，本次未修改：

1. 在 GitHub Repository Secrets 中配置：

```text
TEST_POSTGRES_PASSWORD
```

2. Workflow 中生成临时 `backend/.env.test`：

```text
TEST_POSTGRES_PASSWORD=<GitHub Secret 注入>
TEST_DATABASE_URL=postgresql+psycopg://postgres:<URL 编码后的 Secret>@127.0.0.1:5433/app_test
```

不得在日志中输出这两个变量的值。

3. 启动独立测试数据库：

```powershell
docker compose --env-file backend/.env.test -f compose.test.yml up -d --wait db-test
```

4. 如果邮件测试需要 Mailpit，可单独启动现有开发 Mailpit 服务，但不要启动开发 `db` 作为测试数据库。

5. 删除 CI 中对开发库执行迁移的步骤：

```text
uv run bash scripts/prestart.sh
```

6. 由隔离测试入口自行迁移 `app_test`：

```powershell
cd backend
uv run python scripts/run_isolated_tests.py "Coverage for <sha>"
```

7. 清理时只清理测试容器：

```powershell
docker compose --env-file backend/.env.test -f compose.test.yml down --volumes --remove-orphans
```

### 风险等级

P1。

### 结论

当前 CI 不能使用 `app_test`、`5433` 或测试 Secret，且会因新入口的安全校验失败。

## 4. `backend/htmlcov/` 与 coverage 文件忽略检查

### 当前状态

`backend/.gitignore` 包含：

```text
.coverage
htmlcov
```

实际检查：

| 路径 | 是否存在 | 是否被忽略 |
|---|---|---|
| `backend/htmlcov/` | 是 | 是 |
| `backend/htmlcov/index.html` | 是 | 是 |
| `backend/.coverage` | 是 | 是 |
| `backend/coverage.xml` | 否 | 当前规则未覆盖 |

`git ls-files` 没有发现被跟踪的 `htmlcov` 或 `.coverage` 文件。

### 风险分析

当前覆盖率产物没有进入 Git。

如果未来使用 `coverage xml` 生成 `backend/coverage.xml`，该文件目前不在忽略规则内，可能成为未跟踪文件。

### 风险等级

P2。

### 推荐修改方案

在 `backend/.gitignore` 增加：

```gitignore
coverage.xml
.pytest_cache/
```

`.pytest_cache/` 当前在 Git status 检查时出现权限访问警告，也建议显式忽略。

## 5. `.env.test` 忽略状态

### 当前状态

| 路径 | 存在 | Git 忽略 |
|---|---|---|
| `backend/.env.test` | 是 | 是 |
| `backend/.env.test.example` | 是 | 否 |

忽略来源：

```text
.gitignore:3:backend/.env.test
```

### 风险分析

- 本地真实测试密码不会进入 Git。
- 示例模板可以被版本管理。
- 当前状态符合预期。

### 风险等级

通过，无风险。

## 6. 当前 Git 工作区状态

当前分支：

```text
master
```

HEAD：

```text
aabb90126964a164e02aff39e7c385bb0598236d
```

当前没有 staged 文件。

### 已修改文件

```text
.gitignore
.vscode/launch.json
backend/app/utils.py
backend/pyproject.toml
backend/scripts/test.sh
backend/tests/conftest.py
uv.lock
```

### 未跟踪内容

```text
.idea/
DAY3_REMEDIATION_PLAN.md
DAY4_DATABASE_ISOLATION_PLAN.md
DAY4_ENCODING_FIX_REPORT.md
DAY4_IMPLEMENTATION_REPORT.md
DAY4_PRE_RUNTIME_AUDIT.md
backend/.env.test.example
backend/scripts/run_isolated_tests.py
backend/tests/test_database_isolation.py
compose.test.yml
项目报告/
```

本次审查还会新增：

```text
DAY4_FINAL_AUDIT.md
```

### 如何区分历史修改

以下属于此前工作：

- `.vscode/launch.json` 的解释器配置修改。
- Day 3/Day 4 计划与实施报告。
- `.idea/` 和 `项目报告/`。
- 数据库隔离代码、测试和 Compose 文件。
- 邮件模板 UTF-8 修复。

本次审查没有修改代码或配置，只新增本报告。

### 风险分析

工作区不干净，但尚未 staged。若现在提交，容易把计划文档、IDE 配置和数据库隔离改动混在一起。

### 风险等级

P2。

### 推荐处理

- 按独立主题分批审查和提交。
- 不提交 `.idea/`。
- 报告文档、数据库隔离、邮件编码修复分别处理。
- 不把本次只读审查报告和业务代码混为一个提交，除非人工明确要求。

## 7. 风险汇总

| 编号 | 检查项 | 结果 | 风险等级 |
|---|---|---|---|
| A | `.dockerignore` 排除 `.env.test` | 未排除 | P1 |
| B | CI 使用独立测试数据库 | 未使用，仍为 `app:5432` | P1 |
| C | CI 注入测试 Secret | 未注入 | P1 |
| D | CI 使用隔离测试入口 | 会安全失败 | P1 |
| E | coverage/htmlcov 忽略 | 已忽略 | 通过 |
| F | `backend/.env.test` 忽略 | 已忽略 | 通过 |
| G | `.env.test.example` 可跟踪 | 可跟踪 | 通过 |
| H | Git 工作区 | 多类修改未分离 | P2 |
| I | `coverage.xml` / `.pytest_cache` 忽略 | 未显式覆盖 | P2 |

## 8. 必须修改的文件

进入 Day 5 前必须修改：

1. `.dockerignore`
2. `.github/workflows/test-backend.yml`

建议在本批顺手修改：

3. `backend/.gitignore`

## 9. 推荐修改方案

### `.dockerignore`

增加：

```dockerignore
backend/.env.test
```

### `.github/workflows/test-backend.yml`

- 新增 `TEST_POSTGRES_PASSWORD` Secret 使用。
- 生成临时 `backend/.env.test`，不输出 Secret。
- 使用 `compose.test.yml` 启动 `db-test`。
- 使用 `127.0.0.1:5433/app_test`。
- 删除针对开发 `db/app` 的 `prestart.sh`。
- 由 `run_isolated_tests.py` 执行测试数据库迁移。
- 只清理测试容器。
- 保留 coverage artifact 上传。

### `backend/.gitignore`

建议增加：

```gitignore
coverage.xml
.pytest_cache/
```

## 10. 是否允许进入 Day 5

结论：暂不允许。

原因：

- `.dockerignore` 仍可能把测试环境文件送入 Docker Build Context。
- 后端 CI 仍固定使用开发 `db/app:5432` 和开发迁移流程。
- 新测试入口在现有 CI 中会安全失败，CI 尚不可作为 Day 5 的可靠质量门禁。

允许进入 Day 5 的条件：

1. `.dockerignore` 已排除 `backend/.env.test`。
2. `test-backend.yml` 已切换到 `db-test/app_test:5433`。
3. 测试 Secret 注入方案已完成。
4. CI 不再对开发库执行 `prestart.sh`。
5. CI 使用统一隔离测试入口并成功生成 coverage artifact。

## 11. 本次审查限制

本次没有执行：

- Docker Compose 启动、停止或构建。
- Alembic 迁移。
- Pytest。
- 数据库连接。
- 文件修改。
- Git commit、push、reset、clean 或历史重写。

本报告是 Day 4 收尾的只读审查结论，不代表 CI 或 Docker 构建已完成运行时验证。
