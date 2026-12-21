# Day 4 Phase 2 测试数据库隔离实施报告

## 文档信息

| 项目 | 内容 |
|---|---|
| 项目 | 工业设备智能运维管理平台 |
| 阶段 | Day 4 Phase 2，测试数据库隔离实施 |
| 日期 | 2026-11-10 |
| 当前分支 | `master` |
| 当前 HEAD | `aabb90126964a164e02aff39e7c385bb0598236d` |
| 实施状态 | 代码已修改，运行验证尚未执行 |
| 执行限制 | 未启动 Docker、未执行迁移、未运行 Pytest、未连接数据库、未执行 Git 写操作 |

## 0. 实施结论

测试基础设施已完成以下隔离改造：

- 新增独立 PostgreSQL 测试容器配置 `db-test`，端口 `5433`，数据库 `app_test`。
- 测试入口和 `conftest.py` 都会在导入应用前校验并替换数据库 URL。
- 全局同步 Engine 在创建时绑定测试 URL。
- 数据库物理连接建立时执行 `current_database()` 精确校验。
- 每个测试使用独立外层事务和 SAVEPOINT。
- API 请求通过真实 `get_db` 的 `dependency_overrides` 使用测试事务 Session。
- 原先测试结束删除全部 User 和 Item 的逻辑已移除。
- 新增两个数据库隔离测试，用于验证实际数据库和显式 commit 的外层事务边界。

由于任务明确禁止启动 Docker、执行迁移和运行 Pytest，本次没有完成运行时验收。现有 CI 后端测试工作流也需要在下一批修改中切换到测试数据库。

## 1. 修改和新增的文件

### 1.1 新增文件

| 文件 | 用途 |
|---|---|
| `compose.test.yml` | 独立 `db-test` PostgreSQL 容器 |
| `backend/.env.test.example` | 本地测试环境变量模板，不含真实密码 |
| `backend/scripts/run_isolated_tests.py` | PyCharm 与 PowerShell 共用的隔离测试入口 |
| `backend/tests/test_database_isolation.py` | 实际数据库和 SAVEPOINT 隔离测试 |
| `DAY4_IMPLEMENTATION_REPORT.md` | 本实施报告 |

### 1.2 修改文件

| 文件 | 修改内容 |
|---|---|
| `.gitignore` | 忽略本地 `backend/.env.test` |
| `backend/pyproject.toml` | 将 `python-dotenv` 加入开发依赖 |
| `backend/scripts/test.sh` | 改为统一调用隔离测试入口 |
| `backend/tests/conftest.py` | 导入前 URL 校验、连接守卫、事务 fixture 和依赖覆盖 |
| `uv.lock` | 记录显式 `python-dotenv` 开发依赖 |

### 1.3 未修改的关键文件

- `backend/app/models.py`
- `backend/app/api/routes/`
- `compose.yml`
- `compose.deploy.yml`
- `backend/app/core/db.py`
- `backend/app/core/config.py`
- User 和 Item 业务结构

## 2. 每个文件的修改原因

### `compose.test.yml`

创建独立 PostgreSQL 18 服务：

- 服务名：`db-test`
- 宿主机绑定：`127.0.0.1:5433`
- 容器内端口：`5432`
- 数据库：`app_test`
- 用户：`postgres`
- 健康检查：`pg_isready -U postgres -d app_test`
- 不配置命名卷，容器删除后测试数据消失

Compose 不会自动读取 `backend/.env.test`，因此文件顶部和后续命令都显式使用：

```powershell
docker compose --env-file backend/.env.test -f compose.test.yml up -d --wait db-test
```

### `backend/.env.test.example`

提供两个变量：

- `TEST_POSTGRES_PASSWORD`
- `TEST_DATABASE_URL`

模板中的 URL 只包含变量占位，不包含真实密码。实际本地文件为 `backend/.env.test`，已被 Git 忽略。

### `.gitignore`

新增：

```gitignore
backend/.env.test
```

`backend/.env.test.example` 不在忽略范围内，可安全提交。当前实际 `backend/.env.test` 尚未创建。

### `backend/pyproject.toml` 和 `uv.lock`

测试入口和 conftest 直接使用 `python-dotenv`。此前该包只作为 `pydantic-settings` 的传递依赖存在，为了显式声明直接依赖并避免未来传递依赖变化，已加入开发依赖：

```text
python-dotenv>=1.2.2,<2.0.0
```

`uv lock --check` 已通过。

### `backend/scripts/run_isolated_tests.py`

跨平台测试入口负责：

1. 读取 `backend/.env.test`。
2. 获取 `TEST_DATABASE_URL`。
3. 校验 driver、host、port 和 database。
4. 比较开发库身份和可选生产库身份。
5. 设置子进程的 `DATABASE_URL` 和 `FASTAPI_ENV`。
6. 对测试库运行 Alembic。
7. 执行 coverage 和 Pytest。
8. 输出不含凭据的安全连接摘要。

安全日志只包含：

```text
[db-isolation] host=127.0.0.1 port=5433 database=app_test
```

### `backend/scripts/test.sh`

原脚本直接运行：

```text
FASTAPI_ENV=development coverage run -m pytest tests/
```

现在改为：

```bash
exec python scripts/run_isolated_tests.py "$@"
```

同时移除 `set -x`，避免命令回显。

### `backend/tests/conftest.py`

主要改动：

- 在任何 `app.*` 导入前读取并校验测试环境。
- 设置 `DATABASE_URL` 后才导入 Settings、Engine 和 FastAPI app。
- 校验 Settings 和全局 Engine 都指向 `app_test`。
- 为同步 Engine 注册 `connect` 事件。
- 每个测试建立外层事务和 SAVEPOINT Session。
- 覆盖真实 `get_db` 并在测试后清理。
- 移除无条件删除全部 User 和 Item。
- 将数据库用户相关 fixture 改为 function scope。

### `backend/tests/test_database_isolation.py`

新增两类验证：

1. Settings、全局 Engine 和实际连接数据库名均为 `app_test`。
2. CRUD 内部显式 commit 后，独立连接仍看不到未提交数据，证明 commit 没有突破外层事务。

## 3. 测试数据库连接流程

实施后的连接流程：

```text
开发者创建 backend/.env.test
  -> 启动 db-test：127.0.0.1:5433/app_test
  -> 运行 backend/scripts/run_isolated_tests.py
  -> 读取 TEST_DATABASE_URL
  -> 校验 URL 和数据库身份
  -> 设置子进程 DATABASE_URL=TEST_DATABASE_URL
  -> Alembic 在 app_test 上迁移
  -> 启动 Pytest
  -> conftest 再次读取并校验 TEST_DATABASE_URL
  -> 再次设置 DATABASE_URL
  -> 导入 app.core.config
  -> 导入 app.core.db，创建测试 Engine
  -> 导入 app.main
  -> Engine connect 事件校验 current_database() == app_test
  -> 每个测试建立外层事务和 SAVEPOINT Session
  -> API 请求通过 dependency_overrides 使用该 Session
  -> 测试结束回滚外层事务
```

## 4. 如何证明导入 Engine 前已完成 URL 替换

`backend/tests/conftest.py` 的执行顺序为：

1. 导入标准库、Pytest、dotenv 和 SQLAlchemy 工具。
2. 调用 `configure_test_database()`。
3. 校验并设置 `os.environ["DATABASE_URL"]`。
4. 设置 `FASTAPI_ENV=development`。
5. 之后才导入 `app.core.config`、`app.core.db` 和 `app.main`。

静态代码证据：

- `configure_test_database()` 定义在文件中段。
- 数据库环境设置在 `os.environ["DATABASE_URL"] = test_url`。
- 所有 `app.*` 导入位于该设置之后，并带 `noqa: E402`。
- 导入后再次比较 `settings.DATABASE_URL` 和 `engine.url` 的数据库身份。

因此，当全局 Engine 创建时，进程环境中的 `DATABASE_URL` 已经是测试 URL，而不是根 `.env` 中的开发 URL。

## 5. 如何证明测试连接只会进入 `app_test`

使用多层校验：

### 5.1 URL 白名单

测试只接受规范化后的：

```text
host=127.0.0.1
port=5433
database=app_test
driver=postgresql+psycopg
```

`localhost` 和 `::1` 会规范化为 loopback，再与 `127.0.0.1` 比较。数据库名不再使用“包含 `_test`”判断，而是精确要求 `app_test`。

### 5.2 开发库和生产库排除

测试入口解析根 `.env` 的开发数据库身份；如果测试身份相同则拒绝运行。

如果测试进程显式提供 `PRODUCTION_DATABASE_URL`，测试也解析其身份并拒绝相同数据库。生产凭据不应注入测试环境。

### 5.3 导入后检查

在应用模块导入后检查：

- `settings.DATABASE_URL` 的 host、port、database。
- 全局 `engine.url` 的 host、port、database。

任一不匹配立即终止测试。

### 5.4 实际连接检查

项目 Engine 类型已确认：

```text
sqlalchemy.engine.base.Engine
```

它是同步 Engine，`sqlmodel.Session` 是 SQLAlchemy 同步 Session 的子类。

因此连接守卫监听同步 Engine 的 `connect` 事件：

```python
@event.listens_for(engine, "connect")
def verify_actual_test_database(dbapi_connection, connection_record) -> None:
    ...
    cursor.execute("SELECT current_database()")
    database_name = cursor.fetchone()[0]
    if database_name != "app_test":
        raise RuntimeError("Refusing database connection: expected app_test")
```

该事件在每次建立物理 DBAPI 连接时执行，校验实际数据库名，而不只是 URL。

### 5.5 限制说明

以上控制能保证本仓库正常测试路径不会连接开发或生产数据库。任何人为绕过配置、直接读取开发凭据并自行创建连接的自定义代码，必然需要代码审查阻止；测试框架本身无法阻止恶意代码主动连接任意数据库。

## 6. SAVEPOINT 如何处理显式 commit

每个测试使用：

```python
connection = engine.connect()
transaction = connection.begin()
session = Session(
    bind=connection,
    join_transaction_mode="create_savepoint",
)
```

行为：

1. Connection 先开始外层事务。
2. Session 加入外层事务并创建 SAVEPOINT。
3. 业务 CRUD 或测试代码调用 `session.commit()` 时，只释放当前 SAVEPOINT。
4. 后续 Session 操作会在同一外层事务中创建新的 SAVEPOINT。
5. fixture 最后执行 `transaction.rollback()`，回滚整个外层事务。

现有显式 commit 位于：

- `backend/app/crud.py`
- `backend/app/api/routes/items.py`
- `backend/app/api/routes/users.py`
- `backend/app/api/routes/private.py`
- `backend/tests/api/routes/test_login.py`
- `backend/tests/crud/test_user.py`

这些提交不再需要删除或改写。新增测试使用独立连接验证：

- 同一 Session 能看到显式 commit 后的数据。
- 另一个数据库连接看不到该数据。
- 因此 commit 没有突破外层事务的原子边界。

`init_db()` 内部通过 `crud.create_user()` 执行 commit，该 commit 同样落在 SAVEPOINT 范围内，与外层事务兼容。

## 7. dependency_overrides 的实现方式

`backend/tests/conftest.py` 导入真实依赖对象：

```python
from app.api.deps import get_db
```

Autouse fixture：

```python
@pytest.fixture(autouse=True)
def override_get_db(db: Session) -> Generator[None]:
    def get_test_db() -> Generator[Session]:
        yield db

    app.dependency_overrides[get_db] = get_test_db
    try:
        yield
    finally:
        app.dependency_overrides.pop(get_db, None)
```

实现特点：

- 使用真实的 `get_db` 函数对象作为 key。
- API 和直接 Session 测试共用同一个事务 Session。
- override 在每个测试结束后清理。
- override 本身不关闭或提交 Session，生命周期由 `db` fixture 管理。

### fixture scope 调整

当前 scope：

| Fixture | Scope |
|---|---|
| `db` | function |
| `override_get_db` | function，autouse |
| `client` | module |
| `superuser_token_headers` | function |
| `normal_user_token_headers` | function |

不存在 function scope Session 被 module scope fixture 持有的冲突。

## 8. 未执行的命令和原因

| 未执行操作 | 原因 |
|---|---|
| 创建 `backend/.env.test` | 不允许自动编造密码 |
| 启动 `db-test` | 本阶段禁止启动 Docker |
| 执行 Alembic | 本阶段禁止迁移 |
| 运行 Pytest | 本阶段禁止运行测试 |
| 连接开发数据库 | 禁止连接开发库 |
| 连接生产数据库 | 禁止连接生产库 |
| 删除或重建数据库 | 禁止 |
| `docker compose down -v` | 禁止 |
| Git commit、push、reset、clean | 禁止 |

已执行的只读或本地静态检查：

- 读取当前 Engine 类型，确认同步 Engine。
- Python AST 语法解析。
- `compose.test.yml` YAML 结构解析。
- Ruff 无缓存静态检查。
- `uv lock --check`。
- `git diff --check`。

## 9. 尚未解决的问题

### 9.1 本地测试环境文件尚未创建

`backend/.env.test` 当前不存在，需要人工根据示例创建并填入本地测试密码。真实密码不得提交或写入本报告。

### 9.2 运行时验收尚未执行

由于限制，尚未验证：

- `db-test` 健康检查。
- Alembic 在 `app_test` 上成功迁移。
- 现有 Pytest 用例在 SAVEPOINT 下全部通过。
- FastAPI TestClient 与同一事务 Session 的完整协作。
- 开发数据库记录数在测试前后不变。

### 9.3 CI 工作流尚未切换到测试数据库

`.github/workflows/test-backend.yml` 仍启动开发服务 `db`，数据库为 `app`，端口为 `5432`，并先执行 `prestart.sh`。新的测试入口要求 `TEST_DATABASE_URL` 指向 `db-test/app_test`，因此该 CI 会安全失败，不会回退到开发库。

这是合并前必须处理的问题。建议下一批单独修改测试 CI：

- 使用 `TEST_DATABASE_URL` GitHub Secret 或临时测试数据库服务。
- 不把生产或开发数据库 URL 注入测试环境。
- 由 `run_isolated_tests.py` 执行测试库迁移。
- 仅清理测试容器，不触碰开发数据卷。

### 9.4 Docker 构建上下文

`.dockerignore` 当前没有排除 `backend/.env.test`。Dockerfile 目前没有复制该文件，因此没有直接泄漏；后续应将该规则加入 `.dockerignore`，作为深度防御。

### 9.5 测试密码 URL 编码

如果测试密码包含 `@`、`:`、`/`、`#` 等 URL 特殊字符，必须在 `TEST_DATABASE_URL` 中进行百分号编码。模板已增加提示。

## 10. 后续启动容器、迁移、运行测试的准确命令

以下命令等待人工审核后执行，本次未运行。

### 10.1 创建本地测试配置

```powershell
Copy-Item backend\.env.test.example backend\.env.test
```

然后手动设置：

- `TEST_POSTGRES_PASSWORD`
- `TEST_DATABASE_URL`

只记录到本地 `backend/.env.test`，不得提交或打印。

### 10.2 同步环境

```powershell
uv sync --frozen
```

### 10.3 启动独立测试容器

```powershell
docker compose --env-file backend/.env.test -f compose.test.yml up -d --wait db-test
```

### 10.4 执行迁移和测试

```powershell
cd backend
uv run python scripts/run_isolated_tests.py
```

该入口会先对 `app_test` 执行 Alembic，再运行 coverage 和 Pytest。

统一 Bash 入口：

```powershell
cd backend
uv run bash scripts/test.sh "Coverage for isolated tests"
```

### 10.5 PyCharm 配置

| 字段 | 值 |
|---|---|
| Run target | `backend/scripts/run_isolated_tests.py` |
| Working directory | `backend` |
| Python interpreter | `.venv\Scripts\python.exe` |
| Environment file | 不需要在 PyCharm 中保存密码；脚本读取 `backend/.env.test` |

### 10.6 结束测试容器

```powershell
docker compose --env-file backend/.env.test -f compose.test.yml down --volumes --remove-orphans
```

该命令只引用 `compose.test.yml`，不会操作开发 `app-db-data`。

## 11. Git diff 审查结果

### 11.1 本次预期修改

| 文件 | 状态 |
|---|---|
| `.gitignore` | 修改 |
| `backend/pyproject.toml` | 修改 |
| `backend/scripts/test.sh` | 修改 |
| `backend/tests/conftest.py` | 修改 |
| `uv.lock` | 修改 |
| `compose.test.yml` | 新增 |
| `backend/.env.test.example` | 新增 |
| `backend/scripts/run_isolated_tests.py` | 新增 |
| `backend/tests/test_database_isolation.py` | 新增 |
| `DAY4_IMPLEMENTATION_REPORT.md` | 新增 |

### 11.2 既有未提交内容

以下内容在本次任务前已经存在，或属于其他工作，不应混入本次隔离提交：

- `.vscode/launch.json` 的既有修改。
- `.idea/` 未跟踪目录。
- `DAY3_REMEDIATION_PLAN.md`。
- `DAY4_DATABASE_ISOLATION_PLAN.md`。
- `项目报告/` 目录。

### 11.3 静态审查结果

| 检查 | 结果 |
|---|---|
| Python AST 解析 | 通过 |
| YAML 解析 | 通过 |
| Ruff | 通过 |
| `uv lock --check` | 通过 |
| `git diff --check` | 通过，仅有 LF/CRLF 提示 |
| 生产 Compose 修改 | 无 |
| 业务模型修改 | 无 |
| API 路由修改 | 无 |
| 无条件全表清理 | 已从测试 fixture 移除 |

### 11.4 当前 Git 状态

工作区仍有既有 `.vscode/launch.json` 修改、`.idea/`、Day 3/Day 4 计划和项目报告目录。本次新增的隔离文件尚未提交，也没有 staged 文件。

## 12. 人工审核重点

1. 确认测试容器使用 `127.0.0.1:5433/app_test`。
2. 确认 `backend/.env.test` 的密码策略和 URL 编码。
3. 确认是否可以接受隔离测试入口自动执行 Alembic。
4. 确认 Pytest 运行后是否由人工停止 `db-test`，还是后续交给 CI/脚本管理。
5. 批准后再更新测试 CI 工作流。
6. 获批后启动测试容器、运行迁移和 Pytest。

本阶段到此停止，不启动数据库或运行测试，等待人工审核。
