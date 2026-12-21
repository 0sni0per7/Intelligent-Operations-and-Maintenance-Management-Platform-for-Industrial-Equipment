# Day 4 最终收尾实施报告

## 文档信息

| 项目 | 内容 |
|---|---|
| 项目 | 工业设备智能运维管理平台 |
| 阶段 | Day 4 最终收尾 |
| 日期 | 2026-11-10 |
| 当前分支 | `master` |
| 当前 HEAD | `aabb90126964a164e02aff39e7c385bb0598236d` |
| 修改范围 | Docker 忽略规则、Coverage 忽略规则、后端测试 CI |
| 未执行 | Docker、Alembic、Pytest、GitHub Actions、Git 写操作 |

## 0. 实施结论

Day 4 最终审查发现的两个 P1 问题已修复：

1. `backend/.env.test` 已加入根 `.dockerignore`。
2. 后端测试 CI 已切换到独立测试数据库 `127.0.0.1:5433/app_test`。

同时已补充：

- `coverage.xml` Git 忽略规则。
- `.pytest_cache/` Git 忽略规则。
- 独立 Compose project name。
- GitHub Secret `TEST_POSTGRES_PASSWORD` 注入。
- 测试密码 URL 编码。
- 临时 `.env.test` 创建与可靠清理。
- 单独的 Mailpit 容器启动和清理。

代码级和安全配置级检查已通过，但 GitHub Actions 尚未实际运行。

## 1. 修改文件

| 文件 | 修改类型 | 原因 |
|---|---|---|
| `.dockerignore` | 修改 | 阻止本地测试环境文件进入 Docker Build Context |
| `backend/.gitignore` | 修改 | 忽略 coverage XML 和 Pytest 缓存 |
| `.github/workflows/test-backend.yml` | 修改 | 使用独立测试数据库和 Secret 注入 |
| `DAY4_FINAL_IMPLEMENTATION_REPORT.md` | 新增 | 记录本次实施和验证结果 |

未修改：

- `compose.yml`
- `compose.deploy.yml`
- `compose.test.yml`
- `backend/app/models.py`
- `backend/app/api/routes/`
- 数据库隔离核心代码
- 业务逻辑
- 真实密钥或本地 `backend/.env.test`

## 2. `.dockerignore`

新增：

```dockerignore
backend/.env.test
```

现有其他规则保持不变。

效果：

- 本地测试密码文件不会进入 Docker Build Context。
- Git 忽略规则与 Docker 忽略规则现在都覆盖该文件。

## 3. `backend/.gitignore`

新增：

```gitignore
coverage.xml
.pytest_cache/
```

原有 `.coverage` 和 `htmlcov` 规则保持不变。

验证：

- `backend/coverage.xml` 命中 `backend/.gitignore:9`。
- `backend/.pytest_cache/example` 命中 `backend/.gitignore:10`。
- `backend/.env.test` 继续命中根 `.gitignore`。
- `backend/.env.test.example` 没有被忽略。

## 4. 后端测试 CI

### 4.1 独立 Compose project

Workflow 顶层新增：

```yaml
env:
  COMPOSE_PROJECT_NAME: industrial-equipment-test
```

启动、测试和清理步骤都使用同一个 project name，避免与开发 Compose 项目共享容器和网络资源。

### 4.2 Secret 注入

使用：

```yaml
TEST_POSTGRES_PASSWORD: ${{ secrets.TEST_POSTGRES_PASSWORD }}
```

Secret 只通过步骤环境变量传递，没有写入仓库文件、命令行参数或日志。

### 4.3 临时 `.env.test`

CI 在运行期间生成：

```text
backend/.env.test
```

生成逻辑：

- 从 `TEST_POSTGRES_PASSWORD` 读取 Secret。
- 检查 Secret 是否为空。
- 使用 Python `urllib.parse.quote(password, safe="")` 对密码进行完整 URL 编码。
- 生成 `postgresql+psycopg://...@127.0.0.1:5433/app_test`。
- 只写入 `TEST_DATABASE_URL`。
- 文件权限设为 `0600`。
- 不输出 URL 或密码。

`TEST_POSTGRES_PASSWORD` 本身由启动 Compose 的步骤通过环境变量提供，不写入 `.env.test`，避免 env 文件中特殊字符转义问题。

### 4.4 Mailpit

保留单独 Mailpit：

```text
docker compose up -d --wait mailpit
```

该命令只启动 `mailpit` 服务，不启动开发数据库 `db`。

### 4.5 启动 db-test

CI 使用：

```text
docker compose \
  --env-file backend/.env.test \
  -f compose.test.yml \
  up -d --wait db-test
```

数据库身份：

```text
host=127.0.0.1
port=5433
database=app_test
```

不使用开发数据库 `app:5432`。

### 4.6 测试执行

CI 使用：

```text
uv run python scripts/run_isolated_tests.py "Coverage for <sha>"
```

已验证测试入口接口：

- 无位置参数时，coverage 标题默认为 `coverage`。
- 传入的参数被拼接为 coverage HTML 标题。
- 参数不会作为 Pytest 测试筛选参数传入。
- 测试入口负责测试数据库 Alembic 迁移和 Pytest。

因此 CI 参数使用方式与现有实现一致。

### 4.7 删除开发 prestart

Workflow 中已删除：

```text
uv run bash scripts/prestart.sh
```

不再针对开发数据库执行迁移。

### 4.8 清理步骤

清理步骤使用：

```yaml
if: always()
```

清理内容：

1. 检查当前 project 中是否存在 Mailpit 容器。
2. 停止并删除 Mailpit。
3. 使用 `compose.test.yml` 停止并删除 `db-test`。
4. 删除临时 `backend/.env.test`。

清理命令只涉及：

- `mailpit`
- `db-test`
- 测试 Compose 创建的临时资源

未使用默认 Compose 的 `down -v`，不会操作开发数据库或 `app-db-data`。

清理命令失败会设置 `cleanup_status=1`，最终步骤返回非零状态码。

## 5. 关键 Diff

```diff
# .dockerignore
+backend/.env.test

# backend/.gitignore
+coverage.xml
+.pytest_cache/

# .github/workflows/test-backend.yml
+env:
+  COMPOSE_PROJECT_NAME: industrial-equipment-test

+TEST_POSTGRES_PASSWORD: ${{ secrets.TEST_POSTGRES_PASSWORD }}
+database_url = (
+    "postgresql+psycopg://postgres:"
+    f"{quote(password, safe='')}"
+    "@127.0.0.1:5433/app_test"
+)

+docker compose --env-file backend/.env.test -f compose.test.yml up -d --wait db-test
+uv run python scripts/run_isolated_tests.py "Coverage for ${{ github.sha }}"
+if: always()
+docker compose --env-file backend/.env.test -f compose.test.yml down --volumes --remove-orphans
+rm -f backend/.env.test

-uv run bash scripts/prestart.sh
-docker compose up -d --wait db mailpit
```

## 6. 验证结果

### 6.1 `.dockerignore`

已确认包含：

```text
backend/.env.test
```

### 6.2 Git ignore

`git check-ignore` 结果：

```text
backend/coverage.xml        -> backend/.gitignore:9
backend/.pytest_cache/...   -> backend/.gitignore:10
backend/.env.test           -> .gitignore:3
```

`backend/.env.test.example` 未被忽略。

### 6.3 Workflow YAML

使用 Python PyYAML 解析：

```text
WORKFLOW_YAML_OK
```

确认存在：

- `COMPOSE_PROJECT_NAME=industrial-equipment-test`
- `Start isolated test database`
- `Clean up isolated test resources`

### 6.4 Secret 和数据库身份

Workflow 中已确认存在：

- `${{ secrets.TEST_POSTGRES_PASSWORD }}`
- `postgresql+psycopg`
- `127.0.0.1:5433/app_test`
- `db-test`
- `compose.test.yml`
- `--env-file backend/.env.test`
- `run_isolated_tests.py`

未发现：

- `db mailpit`
- `prestart.sh`
- 默认 Compose 的 `docker compose down -v --remove-orphans`
- `5432/app`
- `127.0.0.1:5432`

### 6.5 Diff

`git diff --check` 通过，仅有已有文件的 LF/CRLF 提示。

本次修改范围仅包括：

- `.dockerignore`
- `backend/.gitignore`
- `.github/workflows/test-backend.yml`

## 7. 未执行的验证

本次没有运行：

- GitHub Actions。
- Docker Compose。
- `db-test` 容器。
- Alembic。
- Pytest。
- 数据库连接。
- Git commit、push、reset、clean。

因此以下仍需 CI 运行时确认：

- GitHub Secret 已正确配置。
- Ubuntu runner 可以拉取 PostgreSQL 18 镜像。
- Mailpit 和 db-test 可以在同一 Compose project 中启动。
- 临时 `.env.test` 能正确被 Compose 和 Python 读取。
- URL 编码后的测试密码可以连接 PostgreSQL。
- `run_isolated_tests.py` 在 CI 中完成迁移和测试。
- 清理步骤在成功和失败分支都能执行。
- Coverage Artifact 仍可上传。

## 8. 剩余风险

### P1：GitHub Secret 尚未验证

需要确认仓库已配置 `TEST_POSTGRES_PASSWORD`。如果未配置，Generate isolated test environment 步骤会立即失败，不会回退到开发数据库。

### P2：CI 尚未实际运行

本报告仅完成本地 YAML 和静态配置验证。必须先运行一次 GitHub Actions，才能确认完整 Docker/Secret/网络生命周期。

### P2：Mailpit 与 db-test 共用测试 project

两个服务使用同一个临时 Compose project 是预期设计，清理顺序为先 Mailpit、后 db-test。

### P2：Coverage Artifact 在测试失败时可能不存在

当前保留原有 Artifact 上传步骤。如果测试在 coverage HTML 生成前失败，Artifact 可能不存在。该行为与原有工作流一致，不属于本次数据库隔离缺陷。

## 9. 是否具备进入 Day 5 的条件

结论：具备进入 Day 5 的代码级条件，但 Day 5 正式开发前应完成一次真实 GitHub Actions 验证。

已满足：

- Docker Build Context 已排除测试环境文件。
- CI 不再使用开发数据库。
- CI 已使用 `app_test:5433`。
- CI 已使用 Repository Secret。
- CI 已使用隔离测试入口。
- CI 已移除开发 prestart。
- CI 清理范围限制在测试资源。
- Coverage Artifact 上传步骤仍保留。

仍建议在 Day 5 开始前完成：

1. 配置 GitHub Secret `TEST_POSTGRES_PASSWORD`。
2. 手动触发或推送分支运行 Test Backend Workflow。
3. 确认 Job 成功、60 个测试通过、Coverage Artifact 上传成功。
4. 确认 Workflow 日志和 Artifact 中不包含临时 `.env.test` 或测试密码。

满足以上运行时条件后，可以正式进入 Day 5。
