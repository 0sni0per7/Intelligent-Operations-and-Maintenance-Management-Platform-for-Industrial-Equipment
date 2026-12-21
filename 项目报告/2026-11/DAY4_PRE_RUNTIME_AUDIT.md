# Day 4 Phase 2.1 运行时验收前安全复核

## 文档信息

| 项目 | 内容 |
|---|---|
| 项目 | 工业设备智能运维管理平台 |
| 阶段 | Day 4 Phase 2.1，运行时验收前只读安全复核 |
| 日期 | 2026-11-10 |
| 当前分支 | `master` |
| 当前 HEAD | `aabb90126964a164e02aff39e7c385bb0598236d` |
| 审查方式 | 只读代码和配置审查 |
| 未执行 | Docker、数据库连接、Alembic、Pytest、Git 写操作 |

## 0. 审查结论

测试数据库隔离主链路设计正确：

- `TEST_DATABASE_URL` 在导入应用前经过精确身份校验。
- 测试进程不会回退到根 `.env` 中的开发 `DATABASE_URL`。
- Alembic 子进程使用经过校验的测试 URL。
- 迁移失败后测试命令立即终止。
- 全局 Engine 是同步 SQLAlchemy Engine，连接守卫使用正确的 `connect` 事件。
- 测试 Session 绑定外层事务，并使用 `join_transaction_mode="create_savepoint"`。
- FastAPI 使用真实 `get_db` 函数对象进行 dependency override。
- Compose 测试数据库只绑定 `127.0.0.1:5433`，数据库为 `app_test`，没有开发数据卷。

当前没有发现会阻止启动 `db-test` 单容器的 P0 代码缺陷。

运行时前仍有三个必须处理的问题：

1. 本地 `backend/.env.test` 尚未创建，测试入口无法启动。
2. `.dockerignore` 尚未排除 `backend/.env.test`，应用镜像构建上下文存在包含秘密的风险。
3. 现有 CI 后端测试工作流仍使用开发 `db/app`，在新的测试入口下会安全失败。

## 1. run_isolated_tests.py 审查

### 1.1 TEST_DATABASE_URL 严格校验

结论：通过。

当前校验包括：

- URL 必须存在。
- driver 必须为 `postgresql+psycopg`。
- URL 必须包含测试密码。
- host 规范化为 loopback 后必须为 `127.0.0.1`。
- port 必须为 `5433`。
- database 必须精确为 `app_test`，不是只检查是否包含 `_test`。
- 与根 `.env` 中的开发数据库身份比较。
- 如果提供了 `PRODUCTION_DATABASE_URL`，与生产数据库身份比较。

当前身份白名单：

```text
("127.0.0.1", 5433, "app_test")
```

潜在改进：

- 测试入口还没有把运行前已经存在的 shell `DATABASE_URL` 作为额外禁止身份检查。
- 由于允许列表已经精确绑定 loopback 测试端口和测试数据库名，正常环境不会因此回退到开发库。
- 该改进列为 P2 防御性增强，不阻止本次本地测试。

### 1.2 Alembic 是否使用经过验证的 URL

结论：通过。

测试入口完成校验后创建子进程环境：

```text
env["DATABASE_URL"] = test_url
env["FASTAPI_ENV"] = "development"
```

随后执行的顺序为：

1. `python -m alembic upgrade head`
2. `coverage run -m pytest tests/`
3. `coverage report`
4. `coverage html`

所有子进程都使用同一个已验证的 `env`。

Alembic 的 `app.alembic.env` 从应用 Settings 获取数据库 URL；进程环境变量优先于根 `.env`，因此迁移使用测试 URL，而不是开发 URL。

### 1.3 迁移失败是否立即终止

结论：通过。

每个子进程都使用 `subprocess.run(..., check=True)`。Alembic 返回非零状态码时会抛出 `CalledProcessError`，测试入口立即返回，不会继续运行 Pytest 或 coverage。

### 1.4 是否会回退到开发 DATABASE_URL

结论：正常测试路径不会回退。

原因：

- 缺少 `TEST_DATABASE_URL` 时测试入口返回错误。
- URL 未精确匹配 `127.0.0.1:5433/app_test` 时立即终止。
- 测试入口显式覆盖子进程 `DATABASE_URL`。
- conftest 还会再次覆盖 `DATABASE_URL`。
- 应用 Settings 和全局 Engine 在覆盖后才导入。
- Engine URL 和 Settings URL 导入后再次校验。

当前风险边界：

- `DEV_DATABASE_URL` 或根 `.env` 读取失败时，错误会被统一处理，不会回退。
- 生产数据库只有在测试进程显式提供 `PRODUCTION_DATABASE_URL` 时才参与比较；测试环境不应注入生产凭据。

### 1.5 是否泄露数据库密码

结论：未发现明文泄露路径。

安全措施：

- 日志只输出 host、port、database。
- URL 解析错误只输出通用错误信息，不输出异常原文。
- conftest 的 URL 配置异常使用通用 Pytest UsageError。
- 连接守卫错误只输出预期数据库名 `app_test`。
- `test.sh` 已移除 `set -x`。
- 子进程使用环境变量传值，不把密码拼进命令行参数。

残余风险：

- 第三方 Alembic/Pytest 的错误输出理论上可能包含被 SQLAlchemy 脱敏后的连接信息。
- 当前代码没有主动打印完整 URL 或密码。

## 2. conftest.py 审查

### 2.1 应用导入顺序

结论：通过。

执行顺序为：

1. 导入标准库、Pytest、dotenv 和 SQLAlchemy 工具。
2. 调用 `configure_test_database()`。
3. 校验并设置 `os.environ["DATABASE_URL"]`。
4. 设置 `FASTAPI_ENV=development`。
5. 导入 `app.api.deps`。
6. 导入 `app.core.config`。
7. 导入 `app.core.db`。
8. 导入 `app.main`。

所有 `app.*` 导入都排在环境设置之后，并由 `noqa: E402` 明确标记。

### 2.2 Engine 连接守卫注册时机

结论：通过。

当前没有在模块导入阶段执行数据库查询：

- `create_engine()` 只创建 Engine 对象，不建立物理连接。
- Settings、模型和 FastAPI app 导入没有执行 `init_db()`。
- 连接守卫在导入后立即注册。
- 第一个 `engine.connect()` 出现在测试 fixture 和隔离测试中。
- `TestClient` 实例化和 `init_db()` 均发生在守卫注册之后。

因此，注册连接守卫之前没有发现数据库查询路径。

### 2.3 Engine 类型与监听方式

项目实际类型：

```text
sqlalchemy.engine.base.Engine
```

`sqlmodel.Session` 是同步 SQLAlchemy Session 子类。

因此：

```python
@event.listens_for(engine, "connect")
```

与当前同步 Engine 匹配。

只有在未来改为 AsyncEngine 时，才应监听 `async_engine.sync_engine`，并重新审查事件签名。

### 2.4 实际数据库校验

结论：通过。

每次新建 DBAPI 连接时执行：

```sql
SELECT current_database()
```

返回值必须精确等于 `app_test`。

该守卫还会覆盖：

- 测试 fixture 的第一个连接。
- API 请求使用的连接。
- 新增隔离测试创建的观察连接。

### 2.5 外层事务与 SAVEPOINT

结论：通过。

当前 Session 创建方式：

```python
connection = engine.connect()
transaction = connection.begin()
session = Session(
    bind=connection,
    join_transaction_mode="create_savepoint",
)
```

生命周期：

1. 先建立 Connection 的外层事务。
2. Session 加入该事务并创建 SAVEPOINT。
3. CRUD、路由和测试代码的 `commit()` 只释放 SAVEPOINT。
4. 后续操作在新 SAVEPOINT 中继续。
5. fixture 最后执行 `transaction.rollback()`。
6. 回滚外层事务会撤销测试中的全部数据和 `init_db()` 提交。

`init_db()` 内部通过 CRUD 执行 commit，但该提交仍受外层事务限制，与 SAVEPOINT 方案兼容。

### 2.6 显式 commit 验证

新增测试使用两个连接验证事务边界：

- 当前 `db` Session 执行 CRUD commit 后能看到新用户。
- 另一个 Engine 连接执行 SELECT 时看不到该用户。
- 说明 commit 没有突破外层事务。

该验证比在同一 Session 中手动 rollback 更准确。

### 2.7 dependency_overrides

结论：通过。

conftest 导入项目真实的：

```python
from app.api.deps import get_db
```

并设置：

```python
app.dependency_overrides[get_db] = get_test_db
```

测试结束后使用同一个函数对象清理：

```python
app.dependency_overrides.pop(get_db, None)
```

API 测试和直接 Session 测试共用同一个事务 Session。

### 2.8 Fixture scope

结论：通过。

| Fixture | Scope | 依赖 |
|---|---|---|
| `db` | function | Engine、外层事务 |
| `override_get_db` | function，autouse | `db` |
| `client` | module | FastAPI app，不直接依赖 `db` |
| `superuser_token_headers` | function | `client`、依赖 override |
| `normal_user_token_headers` | function | `client`、`db` |

没有 function scope Session 被 module scope fixture 持有。

残余风险：

- TestClient 的同步请求可能运行在应用线程池中，而 SQLAlchemy Session 本身不保证跨线程并发安全。
- 当前测试请求是顺序执行的，未发现并发共享 Session。
- 如果后续引入 Pytest 并行请求或多线程测试，需要重新设计 Session override。
- 该风险列为 P2，不阻止当前顺序测试验收。

## 3. compose.test.yml 审查

结论：通过。

| 检查项 | 结果 |
|---|---|
| PostgreSQL 镜像 | `postgres:18` |
| 数据库 | `app_test` |
| 用户 | `postgres` |
| 宿主机绑定 | `127.0.0.1:5433` |
| 容器端口 | `5432` |
| 健康检查 | `pg_isready -U postgres -d app_test` |
| 密码变量 | `${TEST_POSTGRES_PASSWORD:?Variable not set}`，必填 |
| 开发数据卷 | 未使用 |
| restart | `no` |

独立测试容器不会挂载 `app-db-data`，也不会暴露到局域网。

Compose 命令必须显式使用：

```powershell
docker compose --env-file backend/.env.test -f compose.test.yml up -d --wait db-test
```

## 4. .gitignore 与 .dockerignore 审查

### 4.1 Git ignore

结论：通过。

`.gitignore` 已包含：

```gitignore
backend/.env.test
```

检查结果：

- `backend/.env.test` 被忽略。
- `backend/.env.test.example` 不被忽略。
- 当前本地 `backend/.env.test` 不存在。

### 4.2 Docker 构建上下文

结论：存在 P1 风险，但不是启动 `db-test` 单容器的直接阻塞。

`.dockerignore` 尚未排除 `backend/.env.test`。

当前 `backend/Dockerfile` 没有直接 COPY 该文件，因此当前不会进入最终镜像。但是 Docker 构建会把项目根目录作为 Build Context，测试环境文件仍可能发送给本地或远程构建器，并进入构建缓存传输范围。

建议增加：

```dockerignore
backend/.env.test
```

影响：

- 只启动 `postgres:18` 的 `db-test` 不会构建 backend 镜像。
- 本次本地容器测试可以先不构建应用镜像。
- 在任何应用镜像构建、远程构建器或完整 Compose build 前必须修复。

## 5. CI 失败原因

现有 `.github/workflows/test-backend.yml` 会失败，原因是：

1. 仓库不包含 `backend/.env.test`。
2. Workflow 没有设置 `TEST_DATABASE_URL`。
3. Workflow 启动的是开发服务 `db`，数据库为 `app`，端口为 `5432`。
4. 新测试入口精确要求 `127.0.0.1:5433/app_test`。
5. Workflow 在测试前执行 `prestart.sh`，目标是开发数据库，而新入口会自行迁移测试数据库。

新入口会以安全失败方式退出，不会回退到开发库。

### CI 修改建议

仅建议，本次未修改：

- 在 CI 中启动 `db-test`，或者使用 GitHub Actions PostgreSQL service 并精确映射 `127.0.0.1:5433/app_test`。
- 通过 CI Secret 注入测试密码。
- 生成仅供 CI 使用的 `backend/.env.test`，任务结束后删除。
- 显式设置并校验 `TEST_DATABASE_URL`。
- 删除针对开发 `app` 数据库的 `prestart.sh` 步骤。
- 由 `run_isolated_tests.py` 对 `app_test` 执行迁移。
- 清理阶段只清理测试容器，不操作开发数据卷。

## 6. 风险分级

### 必须修复

| 优先级 | 问题 | 影响 | 建议 |
|---|---|---|---|
| P1 | 本地 `backend/.env.test` 不存在 | 测试入口立即安全失败，无法进入运行时验收 | 人工从模板创建并填写本地测试密码 |
| P1 | `.dockerignore` 未排除 `backend/.env.test` | 测试秘密可能进入 Docker Build Context，即使当前不会进入最终镜像 | 增加 `backend/.env.test` 到 `.dockerignore` |
| P1 | CI 仍使用开发 `db/app` | 新测试入口会安全失败，CI 无法通过 | 下一批修改测试 Workflow 使用 `db-test/app_test` |

### 可以暂缓

| 优先级 | 问题 | 原因 |
|---|---|---|
| P2 | 未比较运行前 shell `DATABASE_URL` 身份 | 精确 URL 白名单已阻止正常回退到开发库；增加检查可提升防御深度 |
| P2 | Alembic 子进程没有连接级 `current_database()` 守卫 | 迁移 URL 已在启动前精确校验；可在后续加二次守卫 |
| P2 | TestClient 与单 Session 的跨线程风险 | 当前请求串行；并行测试前需要重新设计 |
| P2 | 验证逻辑在 runner 和 conftest 中重复 | 当前是纵深防御，后续可提取共享模块并增加单元测试 |

### 未发现 P0 代码缺陷

隔离主链路没有发现：

- 回退开发 `DATABASE_URL`。
- 连接开发数据库。
- 测试结束全表删除。
- Alembic 忽略测试 URL。
- 迁移失败后继续运行 Pytest。
- 明文密码写日志。

## 7. 是否允许进入本地 Docker 测试

结论：有条件允许，可以进入“只启动 db-test 单容器”的本地验收。

条件：

1. 人工创建 `backend/.env.test` 并填写本地测试密码。
2. 确认 `.env.test` 中的 URL 精确为 `127.0.0.1:5433/app_test`。
3. 不构建应用镜像，不运行完整 Compose。
4. 使用 `compose.test.yml` 单独启动 `db-test`。
5. 测试完成后只停止 `db-test`。

仍不允许：

- 在修复 `.dockerignore` 前构建 backend 应用镜像或使用远程 Docker Builder。
- 在修改 CI 前合并代码或依赖现有 CI 后端测试。

## 8. 推荐的准确执行命令

以下命令等待人工执行，本次审查未运行。

### 8.1 创建本地测试配置

```powershell
Copy-Item backend\.env.test.example backend\.env.test
```

随后人工填写：

- `TEST_POSTGRES_PASSWORD`
- `TEST_DATABASE_URL`

不得把真实密码写入报告或提交到 Git。

### 8.2 启动独立测试数据库

```powershell
docker compose --env-file backend/.env.test -f compose.test.yml up -d --wait db-test
```

### 8.3 运行隔离测试

```powershell
cd backend
uv run python scripts/run_isolated_tests.py
```

该命令会：

1. 再次校验测试 URL。
2. 对 `app_test` 执行 Alembic。
3. 运行 coverage 和 Pytest。

### 8.4 停止独立测试数据库

```powershell
docker compose --env-file backend/.env.test -f compose.test.yml down --volumes --remove-orphans
```

该命令只使用 `compose.test.yml`，不会操作开发 `app-db-data`。

## 9. 审查限制

本次没有执行：

- Docker Compose 启动或停止。
- 数据库连接。
- Alembic 迁移。
- Pytest。
- 删除、重建数据库或数据卷。
- Git commit、push、reset、clean。

因此，本报告证明的是代码路径和静态配置满足隔离约束，不替代以下运行时验收：

- `current_database()` 在实际连接中返回 `app_test`。
- Alembic 在测试容器中成功执行。
- 原有测试用例在 SAVEPOINT 下全部通过。
- 测试前后开发数据库记录数不变。

## 10. 最终建议

允许进入本地 `db-test` 单容器测试，但必须先完成本地 `.env.test` 配置。

在运行完整应用镜像构建或进入 CI 前，应优先完成：

1. 将 `backend/.env.test` 加入 `.dockerignore`。
2. 修改 CI 测试工作流以使用独立 `app_test`。
3. 可选增加运行前 shell `DATABASE_URL` 的身份比较和 Alembic 连接级数据库守卫。

完成上述条件后，再执行本地容器、迁移和 Pytest 验收。
