# Day 4 Phase 1 测试数据库隔离方案

## 文档信息

| 项目 | 内容 |
|---|---|
| 项目 | 工业设备智能运维管理平台 |
| 阶段 | Day 4 Phase 1，实施前检查与方案设计 |
| 日期 | 2026-11-10 |
| 当前分支 | `master` |
| 当前 HEAD | `aabb90126964a164e02aff39e7c385bb0598236d` |
| 本次状态 | 只分析和生成本报告，未修改业务代码 |
| 执行限制 | 未运行 Pytest，未启动或删除 Docker 容器，未连接数据库，未执行迁移或 Git 写操作 |

## 0. 结论摘要

当前测试存在直接清空开发数据库的高风险：

- 测试读取与开发环境相同的 `DATABASE_URL`。
- 全局 SQLAlchemy Engine 在模块导入时创建。
- 测试 fixture 直接导入该 Engine。
- 测试结束时执行无条件 `delete(Item)` 和 `delete(User)` 并提交。
- 测试脚本没有配置 `TEST_DATABASE_URL`，也没有数据库名称安全断言。

推荐采用最小改动方案：

1. 新建独立 `db-test` PostgreSQL 容器，端口 `5433`，数据库 `app_test`。
2. 在导入任何应用模块之前读取并验证 `TEST_DATABASE_URL`。
3. 将进程中的 `DATABASE_URL` 强制替换为测试 URL，使全局 Engine 从创建时就指向测试库。
4. 在 SQLAlchemy 建立实际连接时检查 `current_database()`，再次拒绝非测试数据库。
5. 每个测试使用外层事务和 SAVEPOINT。
6. 通过 FastAPI `dependency_overrides` 把 `get_db` 替换为同一个事务 Session。
7. 测试结束回滚外层事务，删除全表 DELETE 清理。

本方案不修改 User、Item、生产数据库配置或业务路由。

## 1. 当前数据库架构和连接流程

### 1.1 当前服务配置

| 配置项 | 当前值 |
|---|---|
| PostgreSQL 镜像 | `postgres:18` |
| Compose 服务名 | `db` |
| 容器内端口 | `5432` |
| 宿主机开发端口 | `5432`，由 `compose.override.yml` 暴露 |
| 数据库名 | `app` |
| 默认数据库用户 | `postgres` |
| 健康检查 | `pg_isready -U postgres -d app` |
| 持久化 | 命名卷 `app-db-data` 挂载到 `/var/lib/postgresql` |
| 容器内应用连接 | host=`db`，port=`5432`，user=`postgres`，database=`app`，密码不记录 |
| 宿主机连接 | `localhost:5432/app` |

### 1.2 当前连接链路

```text
根 .env
  -> SettingsConfigDict(env_file="../.env")
  -> Settings.DATABASE_URL
  -> app.core.db 模块导入
  -> create_engine(settings.DATABASE_URL)
  -> app.api.deps 导入全局 engine
  -> get_db 为每个 API 请求创建 Session(engine)
  -> FastAPI 路由使用 SessionDep
```

### 1.3 关键实现

| 环节 | 当前实现 |
|---|---|
| 配置读取 | `backend/app/core/config.py` 的 `Settings` 从 `../.env` 读取数据库 URL |
| Engine 创建 | `backend/app/core/db.py` 在模块导入时执行 `create_engine(...)` |
| Session 生命周期 | `backend/app/api/deps.py` 的 `get_db` 使用 `with Session(engine) as session` |
| 应用入口 | `backend/app/main.py` 导入 API Router，间接导入依赖和 Engine |
| 测试入口 | `backend/tests/conftest.py` 导入全局 Engine、`init_db` 和 FastAPI app |

Engine 在导入时创建，但实际数据库连接通常在第一次执行查询时建立。即便如此，Engine 的 URL 在创建时已经固定，因此在导入 `app.core.db` 或 `app.main` 之后再修改环境变量已经太晚。

## 2. 当前测试风险的代码证据

### 2.1 风险链路

| 步骤 | 代码证据 | 风险 |
|---|---|---|
| 读取开发 URL | `backend/app/core/config.py:18`、`:31` | 测试没有独立配置入口 |
| 创建全局 Engine | `backend/app/core/db.py:7` | Engine URL 在测试 import 时固定 |
| conftest 直接导入 Engine | `backend/tests/conftest.py:8` | 测试模块从未建立独立 Engine |
| session 级 fixture | `backend/tests/conftest.py:15-17` | 所有测试共享一个数据库 Session |
| 全表删除 Item | `backend/tests/conftest.py:20-21` | 无条件删除全部 Item |
| 全表删除 User | `backend/tests/conftest.py:22-24` | 无条件删除全部 User 并提交 |
| 测试入口未覆盖 URL | `backend/scripts/test.sh:6` | 只设置 `FASTAPI_ENV=development` |

### 2.2 显式 commit 位置

应用代码中的显式提交包括：

- `backend/app/crud.py`：创建用户、更新用户、认证升级密码和创建 Item。
- `backend/app/api/routes/items.py`：创建、更新和删除 Item。
- `backend/app/api/routes/users.py`：个人资料、密码、账号删除和管理员操作。
- `backend/app/api/routes/private.py`：开发环境创建用户。

测试代码中的显式提交包括：

- `backend/tests/api/routes/test_login.py:143`
- `backend/tests/api/routes/test_login.py:177`
- `backend/tests/crud/test_user.py:109`

因此，不能只把测试包在 SQLAlchemy 外层事务中；如果 Session 直接使用默认事务模式，路由或 CRUD 内部的 `commit()` 会把数据提交到数据库，外层回滚无法撤销。

### 2.3 当前 fixture 问题

当前 `db` fixture 为 session 级、autouse，并直接使用开发 Engine：

```text
with Session(engine) as session:
    init_db(session)
    yield session
    delete(Item)
    delete(User)
    commit()
```

这会导致：

- 整个测试会话共用一个 Session。
- 测试写入的数据会进入真实目标库。
- 测试失败时 teardown 仍可能执行清理。
- 清理不是按测试回滚，而是清空全部同类数据。
- 测试数据与开发数据没有边界。

## 3. 推荐的测试容器配置

### 3.1 独立服务设计

新增 `compose.test.yml`，不修改现有 `compose.yml` 和 `compose.override.yml`：

```yaml
services:
  db-test:
    image: postgres:18
    environment:
      POSTGRES_PASSWORD: ${TEST_POSTGRES_PASSWORD:?Variable not set}
      POSTGRES_DB: app_test
    ports:
      - "127.0.0.1:5433:5432"
    healthcheck:
      test: ["CMD-SHELL", "pg_isready -U postgres -d app_test"]
      interval: 5s
      timeout: 5s
      retries: 10
      start_period: 10s
    restart: "no"
```

设计要点：

- 使用独立服务名 `db-test`，不与现有 `db` 合并。
- 数据库名精确固定为 `app_test`，不接受任意包含 `_test` 的名称。
- 使用宿主机端口 `5433`，避开开发 PostgreSQL 的 `5432`。
- 只绑定 `127.0.0.1`，不暴露到局域网。
- 不配置命名卷。测试数据只存在容器生命周期内。
- 不使用 `container_name`，避免与开发服务或并行测试冲突。
- 运行测试前显式启动该服务，测试结束后只清理该 Compose 文件定义的服务。

Docker Compose 默认不会加载 `backend/.env.test`。`compose.test.yml` 中的
`${TEST_POSTGRES_PASSWORD}` 只会在以下来源中解析：

- 当前 shell 环境变量。
- 默认根 `.env`，不适用于测试凭据。
- 显式传给 Compose 的 `--env-file backend/.env.test`。

因此所有测试容器命令必须显式使用：

```text
docker compose --env-file backend/.env.test -f compose.test.yml ...
```

不得假设 `backend/.env.test` 会被 Compose 自动读取。

### 3.2 生命周期

建议流程：

```text
使用 backend/.env.test 启动 db-test
  -> 等待健康检查
  -> 在测试数据库执行 Alembic upgrade head
  -> 运行 Pytest
  -> 回滚测试事务
  -> 删除 db-test 容器
```

测试数据不依赖全表删除清理。容器本身是临时环境，事务回滚是每次测试的主要隔离边界。

## 4. 需要修改的文件清单

本阶段不修改这些文件，仅列出后续实施范围：

| 操作 | 文件 | 用途 |
|---|---|---|
| 新增 | `compose.test.yml` | 独立 PostgreSQL 测试容器 |
| 新增 | `backend/.env.test.example` | 测试环境变量模板，不含真实值 |
| 本地新建并忽略 | `backend/.env.test` | 本机测试密码和测试 URL |
| 新增 | `backend/scripts/run_isolated_tests.py` | PyCharm 与 PowerShell 共用测试入口 |
| 修改 | `backend/tests/conftest.py` | 预导入守卫、事务 fixture、依赖覆盖 |
| 修改 | `backend/scripts/test.sh` | 统一调用隔离测试入口 |
| 修改 | `.gitignore` | 忽略 `.env.test`，保留 `.env.test.example` |
| 可选修改 | `backend/pyproject.toml`、`uv.lock` | 显式声明 `python-dotenv` 测试依赖 |

不需要修改：

- `backend/app/models.py`
- `backend/app/core/db.py`
- 生产 `compose.yml`
- 生产 `compose.deploy.yml`
- 现有 API 路由
- Alembic 模型和迁移

如果后续发现 Engine 必须先做工厂化才能满足隔离，应另立任务并先提交架构决策记录，不应在本阶段顺带重构。

## 5. TEST_DATABASE_URL 配置方案

### 5.1 测试环境变量

本地 `backend/.env.test` 建议包含：

```dotenv
TEST_POSTGRES_PASSWORD=
TEST_DATABASE_URL=
```

说明：

- 文件只用于本地测试，不提交到 Git。
- `TEST_POSTGRES_PASSWORD` 由开发者本地填写。
- `TEST_DATABASE_URL` 的数据库身份必须精确为：
  host=`127.0.0.1`，port=`5433`，database=`app_test`。
- 不在本报告中记录真实密码或完整 URL。

建议提供不含值的 `backend/.env.test.example`：

```dotenv
# 本文件只提供变量名，不包含真实凭据
TEST_POSTGRES_PASSWORD=
TEST_DATABASE_URL=
```

### 5.2 环境加载顺序

测试入口必须严格执行：

```text
读取 backend/.env.test
  -> 获取 TEST_DATABASE_URL
  -> 解析 URL 的 host、port、database、driver
  -> 校验 host、port、database 精确等于测试容器配置
  -> 比较规范化后的开发库和生产库身份
  -> 设置 os.environ["DATABASE_URL"] = TEST_DATABASE_URL
  -> 设置 os.environ["FASTAPI_ENV"] = "development"
  -> 再导入 app.core.config
  -> 再导入 app.core.db
  -> 再导入 app.main
```

`FASTAPI_ENV` 暂时保持 `development`，以保持现有 private 路由测试行为。此次整改只隔离数据库，不引入新的应用环境枚举。

### 5.3 数据库身份校验

测试启动时只输出以下安全信息，不输出完整 URL 或密码：

```text
[db-isolation] host=127.0.0.1 port=5433 database=app_test
```

校验规则：

1. `TEST_DATABASE_URL` 必须存在。
2. URL driver 必须为 `postgresql+psycopg`。
3. host 必须精确为 `127.0.0.1`。
4. port 必须精确为 `5433`。
5. database 必须精确为 `app_test`。
6. 测试数据库身份不得与当前开发 URL 完全相同。
7. 如果测试进程提供了 `PRODUCTION_DATABASE_URL`，测试数据库身份不得与它相同。
8. 生产凭据不应注入测试进程；测试入口不读取生产环境文件。

数据库身份使用规范化后的 `(host, port, database)` 三元组比较，不比较密码。

推荐校验逻辑：

```python
from sqlalchemy.engine import make_url

EXPECTED_TEST_IDENTITY = ("127.0.0.1", 5433, "app_test")


def identity(raw_url: str) -> tuple[str, int, str]:
    url = make_url(raw_url)
    if not url.host or not url.database:
        raise pytest.UsageError("Database URL is incomplete")
    return (
        url.host.lower(),
        url.port or 5432,
        url.database,
    )


test_url = os.environ["TEST_DATABASE_URL"]
parsed = make_url(test_url)
if parsed.drivername != "postgresql+psycopg":
    pytest.exit("Test database must use psycopg", returncode=2)
if identity(test_url) != EXPECTED_TEST_IDENTITY:
    pytest.exit("Test database identity mismatch", returncode=2)

development_url = load_development_url_without_logging()
if development_url and identity(development_url) == identity(test_url):
    pytest.exit("Test database equals development database", returncode=2)

production_url = os.getenv("PRODUCTION_DATABASE_URL")
if production_url and identity(production_url) == identity(test_url):
    pytest.exit("Test database equals production database", returncode=2)
```

`load_development_url_without_logging()` 只返回用于比较的规范化身份，错误信息不得包含密码或完整 URL。

## 6. Engine 和 Session 隔离方案

### 6.1 为什么在 conftest 顶部设置环境

当前全局 Engine 在 `app.core.db` 导入时创建。解决方案不是修改业务 Engine，而是在测试进程启动阶段先替换数据库 URL：

```python
# 必须在导入 app.* 之前执行
os.environ["DATABASE_URL"] = test_database_url

# 之后才允许
from app.core.config import settings
from app.core.db import engine, init_db
from app.main import app
```

这样即使现有业务代码继续使用全局 `engine`，它创建的也是测试 Engine，不会保留开发 URL。

### 6.2 连接级第二道防线

项目当前使用 `sqlmodel.create_engine` 创建同步 SQLAlchemy `Engine`，
`sqlmodel.Session` 继承同步 SQLAlchemy Session。因此应监听同步 Engine 的
`connect` 事件，而不是假定异步 Engine。

实施时应显式断言类型，并在测试 Engine 上注册 `connect` 事件。该事件在
DBAPI 连接创建成功后触发：

```python
from sqlalchemy import event
from sqlalchemy.engine import Engine

assert isinstance(engine, Engine), "Isolation guard expects a sync Engine"

expected_database = make_url(test_url).database

@event.listens_for(engine, "connect")
def verify_test_database(dbapi_connection, connection_record):
    with dbapi_connection.cursor() as cursor:
        cursor.execute("SELECT current_database()")
        database_name = cursor.fetchone()[0]
    if database_name != expected_database:
        raise RuntimeError(
            f"Refusing database connection: expected {expected_database}"
        )
```

`expected_database` 必须来自已通过白名单校验的 `TEST_DATABASE_URL`，并精确等于
`app_test`。连接事件中只校验实际数据库名，不把 `inet_server_port()` 与宿主机的
`5433` 比较；PostgreSQL 在测试容器内部监听的是 `5432`，`5433` 只是宿主机映射端口。

当前 Engine 是同步 Engine，因此监听 `engine` 是合适的。如果未来改为
`AsyncEngine`，应监听 `async_engine.sync_engine` 的 `connect` 事件，不能直接
套用当前同步监听代码。

### 6.3 测试 Session fixture

推荐 fixture 形态：

```python
@pytest.fixture
def db() -> Generator[Session]:
    connection = engine.connect()
    transaction = connection.begin()
    session = Session(
        bind=connection,
        join_transaction_mode="create_savepoint",
    )
    try:
        init_db(session)
        yield session
    finally:
        session.close()
        transaction.rollback()
        connection.close()
```

关键点：

- `db` 改为 function scope，每个测试拥有独立外层事务。
- `init_db` 在测试事务内执行，提交只释放 SAVEPOINT。
- 测试结束先关闭 Session，再回滚外层事务。
- 不再执行 `delete(User)` 或 `delete(Item)`。
- 不需要修改 `app.core.db` 的全局 Engine 创建方式。

现有 `client` fixture 可以继续保持 module scope，但依赖数据库的登录用户 fixture 必须改为 function scope，以便每个测试绑定独立事务。

## 7. SAVEPOINT 与显式 commit 的兼容性

### 7.1 关键行为

当 Session 绑定到一个已有外层事务的 Connection，并使用：

```python
Session(
    bind=connection,
    join_transaction_mode="create_savepoint",
)
```

Session 的 `commit()` 释放当前 SAVEPOINT，而不是提交 Connection 上的外层事务。

测试结束时：

```python
transaction.rollback()
```

会回滚外层事务以及在外层事务内产生的全部 SAVEPOINT 影响，因此业务代码和测试代码中的显式 commit 不会污染数据库。

### 7.2 必须验证的路径

| 场景 | 验证内容 |
|---|---|
| API 创建用户 | 路由内 `commit()` 后，同一测试可见，测试结束后消失 |
| CRUD 创建用户 | `crud.create_user()` 的 `commit()` 后仍可回滚 |
| 更新密码 | `update_user()` 的 `commit()` 不突破外层事务 |
| 创建 Item | Item 路由的 `commit()` 不突破外层事务 |
| 删除 Item | 删除在 SAVEPOINT 内可回滚 |
| 登录认证升级 Bcrypt | 测试内 `db.commit()` 不持久化 |
| 异常中断 | `finally` 中仍执行 rollback |

### 7.3 不允许的简化

- 不能只把现有 `Session(engine)` 包在 `with` 中。
- 不能依赖测试结束的全表 DELETE。
- 不能把 `commit()` 改成全局禁用，因为这会改变生产代码行为。
- 不能为了让测试通过而删除业务提交。
- 不能把测试 Session 设为 autocommit 或关闭事务。

## 8. dependency_overrides 设计

FastAPI 路由通过 `SessionDep` 使用 `get_db`。测试必须覆盖同一个依赖函数对象：

```python
from app.api.deps import get_db

@pytest.fixture(autouse=True)
def override_get_db(db: Session):
    def get_test_db():
        yield db

    app.dependency_overrides[get_db] = get_test_db
    try:
        yield
    finally:
        app.dependency_overrides.pop(get_db, None)
```

要求：

- 覆盖值必须使用真实的 `get_db` 函数对象，而不是重新定义一个同名函数。
- API 请求和直接调用 CRUD 的测试必须共用同一个 `db` Session。
- override 在测试结束必须清理，避免污染后续测试。
- override 结果不能再次创建独立 Session。
- 不在 override 中执行 commit 或 rollback，生命周期由 `db` fixture 管理。
- 如果后续引入多租户依赖，同样使用 dependency override，不修改生产依赖。

## 9. 测试执行命令

以下命令仅作为未来实施后的标准命令，本次未执行。

### 9.1 启动独立测试容器

```powershell
docker compose --env-file backend/.env.test -f compose.test.yml up -d --wait db-test
```

### 9.2 PowerShell 运行测试

```powershell
cd backend
uv run python scripts/run_isolated_tests.py
```

### 9.3 PyCharm 运行测试

建议创建 Python Run Configuration：

| 字段 | 值 |
|---|---|
| Script | `backend/scripts/run_isolated_tests.py` |
| Working directory | `backend` |
| Interpreter | 项目 `.venv\Scripts\python.exe` |
| Environment | 由脚本读取 `backend/.env.test`，无需在 IDE 中保存密码 |

该入口负责：

1. 读取并验证 `TEST_DATABASE_URL`。
2. 设置 `DATABASE_URL`。
3. 对 `app_test` 执行 Alembic 迁移。
4. 调用 Pytest。
5. 保留现有 coverage 输出。

### 9.4 结束测试容器

```powershell
docker compose --env-file backend/.env.test -f compose.test.yml down --volumes --remove-orphans
```

该命令只能操作 `compose.test.yml` 中的 `db-test`，不得对现有开发 Compose 执行 down 或删除 `app-db-data`。

## 10. 数据安全验收标准

### 10.1 启动前阻断

- 未设置 `TEST_DATABASE_URL` 时测试立即退出。
- URL host、port、database 不等于 `127.0.0.1`、`5433`、`app_test` 时测试立即退出。
- 测试库与开发库身份相同时测试立即退出。
- 测试库与显式提供的生产库身份相同时测试立即退出。
- URL 校验失败时，不导入 `app.core.db`，不创建 Engine。
- 数据库守卫错误信息不输出密码、完整 URL 或 Token。

### 10.2 连接级验证

- Engine URL 的 host、port、database 精确为 `127.0.0.1`、`5433`、`app_test`。
- 每次新建物理连接时 `SELECT current_database()` 精确返回 `app_test`。
- 测试启动输出只显示 host、port 和 database。
- 若测试库被误配置为 `app`、`postgres` 或生产库名，连接被拒绝。

### 10.3 事务级验证

- 创建用户后，测试内可见。
- 测试结束后，该用户不可见。
- 创建 Item、更新 Item、删除 Item 都不跨测试保留。
- 显式 `db.commit()` 和 `db.refresh()` 仍可工作。
- 测试异常、断言失败和 fixture 清理异常都能触发 rollback。
- 测试前后开发库记录数和摘要保持不变。

### 10.4 代码级验证

- `backend/tests/conftest.py` 不再导入开发 Engine 后再设置 URL。
- `backend/tests/conftest.py` 不再包含无条件 `delete(User)` 或 `delete(Item)`。
- 所有 API 测试通过 `dependency_overrides` 使用测试 Session。
- 只有测试入口设置测试数据库 URL。
- 生产 `compose.yml`、`compose.deploy.yml` 和业务模型没有变化。

## 11. 回滚方案

| 失败场景 | 回滚动作 |
|---|---|
| 测试容器无法启动 | 停止并删除 `db-test`，保留现有开发容器和卷 |
| 数据库守卫误判 | 只回滚测试入口和 conftest 提交，不修改开发数据库 |
| SAVEPOINT 行为不符合预期 | 停止测试，保留失败证据，回退测试 fixture 修改 |
| 迁移在测试库失败 | 仅重建 `app_test` 容器；不得操作 `app-db-data` |
| 测试数据未回滚 | 停止测试，销毁 `db-test`，先修复事务隔离后再运行 |
| 发现生产或开发 URL 被使用 | 立即终止测试，检查连接日志，确认开发数据未受影响后再整改 |
| 代码变更失败 | 使用正常的反向提交或重新应用补丁；禁止 reset、clean 或删除开发卷 |

回滚不涉及：

- 删除开发数据库。
- 删除 `app-db-data`。
- 停止现有开发容器。
- 修改生产部署。
- 重写 Git 历史。

## 12. 需要用户审批的事项

1. 批准新增 `compose.test.yml` 和 `db-test` 服务。
2. 批准测试容器使用 `127.0.0.1:5433` 和数据库名 `app_test`。
3. 批准新增本地 `.env.test`，并在 `.gitignore` 中忽略。
4. 批准新增 `backend/.env.test.example`。
5. 批准新增跨平台测试入口 `backend/scripts/run_isolated_tests.py`。
6. 批准修改 `backend/tests/conftest.py` 的 fixture、会话和清理逻辑。
7. 批准修改 `backend/scripts/test.sh` 以统一调用测试入口。
8. 批准将 `python-dotenv` 显式加入测试依赖并更新锁文件。
9. 批准在后续验收阶段启动 `db-test`、执行测试库迁移和运行 Pytest。
10. 批准任何最终 Git 提交。

## 13. 如何证明测试绝不会连接开发数据库

在“本仓库测试入口和测试 fixture”这个边界内，可以通过四层证据证明测试不会连接开发库：

### 第一层：物理隔离

测试使用独立 `db-test` 容器，宿主端口 `5433`，数据库 `app_test`。开发和测试不是同一个 PostgreSQL 实例，也不是同一个数据库名。

### 第二层：导入前改写

在导入 `app.core.config`、`app.core.db` 和 `app.main` 之前，测试入口先校验
`TEST_DATABASE_URL` 的 host、port、database，确认其精确匹配测试容器，再把进程中的
`DATABASE_URL` 强制设为该 URL。因此全局 Engine 从创建时就只有一个候选 URL。

### 第三层：连接时断言

SQLAlchemy `connect` 钩子对每个新建物理连接执行：

```sql
SELECT current_database()
```

返回值必须精确等于 `app_test`，不能只检查名称是否包含 `_test`。即使 URL 拼装错误
或某个测试绕过 URL 检查，也不会继续对开发库执行后续业务 SQL。

### 第四层：数据不变验证

验收阶段在测试进程之外，对开发库执行只读记录数或摘要查询：

```text
测试前读取 User / Item 数量
测试后再次读取
比较结果完全一致
```

该验证不参与测试数据库流程，不向测试进程暴露开发 URL。更严格的验收可在停止开发数据库后运行测试；如果测试错误依赖开发库，连接应直接失败。但停止容器属于需要单独审批的操作，本阶段不执行。

边界说明：任何测试框架都无法阻止人为编写绕过配置、直接读取开发凭据并手动创建连接的恶意代码。针对本仓库现有代码和批准的测试入口，上述四层控制足以证明正常测试路径不会连接开发数据库，并将该保证固化为可测试的工程约束。

## 14. 推荐实施顺序

1. 人工确认本方案和测试容器端口。
2. 创建 `compose.test.yml`、`.env.test.example` 和本地 `.env.test`。
3. 修改 `.gitignore`，确保 `.env.test` 不进入 Git。
4. 实现跨平台测试入口。
5. 重写 conftest 的预导入守卫、Engine 连接断言和事务 fixture。
6. 修改 `dependency_overrides` 的 Session fixture。
7. 将现有 session/module scope 的数据库 fixture 改为 function scope。
8. 保留 API 和 CRUD 测试业务逻辑，不修改 User、Item 和路由行为。
9. 启动 `db-test`，执行测试库迁移。
10. 运行完整的后端测试和覆盖率。
11. 验证开发库记录数不变。
12. 提交独立整改分支和验收报告。

## 15. 当前最需要优先处理的问题

1. **测试入口尚未阻止开发数据库连接**：当前 conftest 直接导入开发 Engine，必须最先改为导入前设置测试 URL。
2. **测试 teardown 会删除全部 User 和 Item**：必须在任何 Pytest 执行前移除全表 DELETE，并改为事务回滚。
3. **显式 commit 会突破普通事务**：必须使用 SAVEPOINT 模式并覆盖 `get_db`，否则测试看似回滚，实际仍可能提交数据。

本报告只完成实施前检查和方案设计，没有修改任何业务代码，也没有执行测试、Docker、数据库迁移或 Git 写操作。等待项目负责人确认后再进入实现阶段。
