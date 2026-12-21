# Day 7 工程质量与测试验收整理报告

> 报告整理日期：2026-11-17
>
> Day 7 执行记录日期：2026-11-14
>
> 时区：Asia/Shanghai
>
> 报告性质：只读核对、测试结果汇总与未关闭问题记录。
>
> 验收状态：**待项目负责人审查确认。本报告不构成最终验收通过结论。**

## 1. 文档说明与证据边界

本报告整理 Day 7 已完成的工程治理、测试、构建和测试数据库结果，供项目负责人最终审查。整理过程中未修改业务代码、配置、依赖、迁移或测试代码，也未重新执行完整测试。

本文件原有 2026-11-14 同名草稿，其中记录的 `13 passed`、`19.77s` 属于旧口径。本文前置部分采用本次核对后的 Day 7 结果，即：

- OpenAPI 契约测试：`10 passed`。
- 完整后端测试：`137 passed, 0 failed, 16.37s`。

为避免丢失历史资料，2026-11-14 原稿完整保留在文末“附录 A”，仅供追溯，不再作为本次定稿的结论口径。

## 2. Day 7 完成的工程治理工作

### 2.1 将 Lint 改为只读检查

Day 7 确认根目录 `bun run lint` 原先最终调用：

```text
biome check --write --unsafe
```

该命令会写回文件，并允许执行 unsafe 自动修复，不适合作为 CI 或验收阶段的只读检查入口。

已完成调整：

- `frontend/package.json` 的 `lint` 改为纯检查，不再包含 `--write --unsafe`。
- 新增显式 `format` 命令，写盘行为只在主动格式化时发生。
- 根目录 `package.json` 新增 `format` 转发命令。

当前命令边界：

```text
lint   -> biome check
format -> biome check --write --unsafe
```

### 2.2 修复 Windows 行尾导致的误报和隐式变更

确认本机 Git 配置使用 `core.autocrlf=true`，工作区文件为 CRLF，而 Biome 默认要求 LF。原检查命令因此既可能批量改变物理行尾，也可能在只读模式下报告大量格式错误。

已完成调整：

- `frontend/biome.json` 设置 `formatter.lineEnding = "auto"`。
- Windows 工作区保留 CRLF，Linux/CI 可继续使用 LF。
- 排除生成的 `frontend/openapi.json`，避免生成物触发源码格式错误。

### 2.3 核对 OpenAPI Client 生成流程

已完成：

- 核对 `scripts/generate-client.sh` 仍使用 `FASTAPI_ENV=development`。
- 核对专用 `backend/scripts/generate_openapi.py` 生成路径。
- 确认 OpenAPI JSON 可正常解析。
- 确认生成结果与前端现有 OpenAPI 输入结构一致。
- 确认 OpenAPI Client 生成后可由前端生产构建消费。

development 配置读取顶层 `.env` 时会打印模板密钥 `UserWarning`，但生成命令退出码为 0，且没有为消除 warning 修改环境文件、默认密钥保护或生成流程。

### 2.4 完成环境文件隐私与凭据风险核对

已按只读方式检查：

- 根目录 `.env`
- `frontend/.env`
- `backend/.env.test`
- `backend/.env.test.example`

专项报告结论是未发现真实 API Key、Token、私钥、个人邮箱、手机号或外部 API 地址；发现的结构性风险是根目录 `.env` 仍由 Git 跟踪，未来若写入真实凭据会进入版本历史。本报告不输出任何环境变量值。

## 3. 关键命令及真实执行结果

| 命令 | 结果 | 证据口径 |
| --- | --- | --- |
| `docker compose --env-file backend/.env.test -f compose.test.yml up -d --wait db-test` | 启动成功；PostgreSQL 18.6 输出 `database system is ready to accept connections` | Day 7 容器启动记录及 PostgreSQL 日志 |
| `uv run python scripts/run_isolated_tests.py` | `137 passed, 0 failed, 16.37s` | Day 7 完整后端测试执行结果 |
| `uv run pytest tests/api/test_openapi_contract.py -q` | `10 passed` | Day 7 OpenAPI 契约测试结果；当前测试文件包含 10 个测试函数 |
| `bun run --filter frontend build` | 通过；Vite 转换 2,504 个模块，输出 `built in 566ms`，退出码 0 | 既有前端构建执行记录及构建产物 |
| `bun run lint` | 通过；`Checked 72 files`；`No fixes applied`；退出码 0 | Day 7 Lint 专项报告 |
| `bun run format` | 通过；`Checked 72 files`；`No fixes applied`；退出码 0 | Day 7 显式格式化验证 |
| `FASTAPI_ENV=development uv run python scripts/generate_openapi.py` | 退出码 0；JSON 可解析；输出 39,387 bytes | Day 7 生成流程核对 |
| OpenAPI 结构比较 | `OPENAPI_STRUCTURALLY_EQUAL=true` | Day 7 生成结果核对 |
| `git diff --check`（Day 7 修改范围） | 通过 | Day 7 专项报告 |

### 3.1 后端完整测试

完整后端测试结论：

```text
137 passed, 0 failed, 16.37s
```

已知 warning 仍存在，但不改变测试通过结果。本报告不把“无 warning”作为通过条件，也不对 warning 做抑制。

### 3.2 OpenAPI 契约测试

契约测试结论：

```text
10 passed
```

当前 `backend/tests/api/test_openapi_contract.py` 实际包含 10 个测试函数，覆盖：

- Device 和 DeviceCategory OpenAPI 操作存在性。
- Operation ID 唯一性。
- Bearer Security 声明。
- 401、403、404、409、422 响应声明。
- 业务 422 与校验 422 结构。
- Update nullable 语义。
- `DevicePublic.status` required。
- `device_code` 查询长度限制。
- `category_ids` 更新语义说明。

### 3.3 前端生产构建

执行：

```text
bun run --filter frontend build
```

结果：

- `tsc` 与 `vite build` 流程完成。
- 转换 2,504 个模块。
- `built in 566ms`。
- 退出码为 0。

当前 `backend/app/frontend/index.html` 生成于 2026-11-14 11:08:05，与 Day 7 构建记录时间相符。后端启动前后端构建产物必须先存在，这是当前部署顺序约束，不是本次未关闭缺陷。

## 4. 测试数据库启动与健康状态

### 4.1 配置身份

测试数据库配置为：

- Compose 服务：`db-test`
- 镜像：`postgres:18`
- 宿主地址：`127.0.0.1:5433`
- 数据库：`app_test`
- 健康检查：`pg_isready -U postgres -d app_test`

该配置与开发数据库 `app:5432` 分离，测试入口还要求 URL 精确指向 `127.0.0.1:5433/app_test`。

### 4.2 Day 7 启动和健康检查

Day 7 启动记录：

```text
2026-11-14 03:14:06 UTC / 11:14:06 Asia/Shanghai
PostgreSQL 18.6 启动
database system is ready to accept connections
```

停止前最近 5 次健康检查均满足：

```text
ExitCode: 0
Output: /var/run/postgresql:5432 - accepting connections
```

容器最终于 2026-11-14 12:02:21 Asia/Shanghai 正常退出：

```text
Status: exited
ExitCode: 0
OOMKilled: false
Error: ""
```

PostgreSQL 日志同时显示 `received fast shutdown request` 和 `database system is shut down`，属于正常停止。

### 4.3 当前状态说明

截至 2026-11-17 本次报告整理时，该容器仍处于已退出状态，未作为长期运行服务保留。Docker State 中的最终 `Health.Status` 为 `unhealthy`，但 `FailingStreak` 为 0，且停止前连续健康检查均以退出码 0 返回 `accepting connections`。该状态反映的是容器停止后的状态，不应解释为 Day 7 启动失败。

再次执行数据库测试前，需要重新启动测试数据库：

```text
docker compose --env-file backend/.env.test -f compose.test.yml up -d --wait db-test
```

PostgreSQL 日志中的少量唯一键冲突和外键 RESTRICT 错误来自负向测试用例，相关行为在完整测试中通过，不是未处理的运行时故障。

## 5. StarletteDeprecationWarning

### 5.1 警告原文

当前只读导入 `starlette.testclient` 时实际输出：

```text
<string>:1: StarletteDeprecationWarning: Using `httpx` with `starlette.testclient` is deprecated; install `httpx2` instead.
```

当前依赖版本：

```text
Starlette=1.3.1
httpx=0.28.1
```

导入位置：

```text
.venv/Lib/site-packages/starlette/testclient.py
```

`uv.lock` 当前记录 `starlette 1.3.1`、`httpx 0.28.1`，没有 `httpx2` 依赖条目。

### 5.2 影响判断

- 完整后端测试仍为 `137 passed, 0 failed`。
- OpenAPI 契约测试仍为 `10 passed`。
- 前端生产构建通过。
- warning 未改变 API 契约、数据库结构或运行时行为。

风险等级：低，属于依赖维护事项。

### 5.3 暂缓升级依赖的决定

Day 7 决定暂缓升级至 `httpx2`，不在验收整理阶段修改依赖或锁文件。

理由：

1. 当前 warning 不阻塞测试、构建或 API 行为。
2. `httpx2` 涉及 Starlette TestClient 测试链路迁移，需单独验证 FastAPI、Starlette、TestClient 和锁文件兼容性。
3. Day 7 的任务边界是报告与测试验收，不包含依赖升级。
4. 验收期间变更依赖会改变已验证环境，降低测试结果的可追溯性。

后续处理要求：

- 在独立依赖维护任务中评估 `httpx2`。
- 使用 `uv` 正式更新依赖和锁文件。
- 迁移后重新执行完整后端测试、10 项 OpenAPI 契约测试和前端生产构建。
- 不使用全局 warning 抑制掩盖该问题。

## 6. 当前真实存在的未关闭问题

以下事项在本次整理时仍存在，均未在报告中表述为已解决：

| 事项 | 当前状态 | 影响 | 建议后续动作 |
| --- | --- | --- | --- |
| Starlette/httpx 弃用 warning | 未关闭 | 当前测试通过；未来 Starlette 支持路径可能变化 | 单独立项评估 `httpx2`，更新锁文件并回归测试 |
| 根目录 `.env` 仍被 Git 跟踪 | 未关闭 | 当前为占位值，但未来写入真实值会进入版本历史 | 评估改为 `.env.example` 并忽略本地 `.env`，由负责人安排 |
| `packages/react-email/package.json` 仍使用 unsafe 写盘 lint | 未关闭 | 不在根目录当前 Lint 链路内，未来检查可能隐式改文件 | 后续复用前端 lint/format 分离方案 |
| Git 工作区存在未提交源码、配置、测试和报告变更 | 未关闭 | 当前变更边界较宽，提交和回滚责任需由负责人确认 | 最终验收前由负责人划分提交批次，不在本报告任务中处理 |

以下内容不是本次未关闭问题：

- 分类名称冲突已经具备领域异常和 API 409 映射。
- 测试环境弱密钥告警已经修复。
- 开发数据库与测试数据库隔离已经落地。
- OpenAPI 契约、前端 Client 和前端生产构建已经完成验证。
- 测试数据库启动失败不是当前问题；Day 7 启动和健康检查已有成功记录。

## 7. 实际核对过的资料

本次报告核对范围包括：

- `AGENTS.md`
- `项目报告/2026-11/DAY7_FINAL_ACCEPTANCE_REPORT.md` 原稿
- `项目报告/2026-11/DAY7_LINT_AND_GENERATION_SCRIPT_CHECK_REPORT.md`
- `项目报告/2026-11/DAY6_FRONTEND_CLIENT_GENERATOR_FIX_REPORT.md`
- `项目报告/2026-11/DAY6_OPENAPI_CONTRACT_FIX_REPORT.md`
- `项目报告/2026-11/DAY6_REMAINING_ISSUES_FIX_REPORT.md`
- `package.json`
- `frontend/package.json`
- `frontend/biome.json`
- `packages/react-email/package.json`
- `compose.test.yml`
- `backend/scripts/run_isolated_tests.py`
- `backend/tests/api/test_openapi_contract.py`
- `backend/app/frontend/index.html`
- `uv.lock` 中的 Starlette/httpx 版本记录
- `db-test` 容器 State、Health、PostgreSQL 日志
- 当前 Git 跟踪状态和工作区状态

## 8. 修改范围与交付限制

本任务仅整理报告。除本报告文件外，未修改：

- 业务代码
- 配置文件
- 依赖文件
- 数据库迁移
- 测试代码
- 其他既有报告和审计资料

本报告不重新执行完整测试，不把整理动作解释为重新验收。最终验收由项目负责人审查后确认。

---

# 附录 A：2026-11-14 原稿（保留追溯）

> 本附录为原文件内容，完整保留。原稿中的 `13 passed`、`19.77s` 和自行给出的通过结论不作为 2026-11-17 定稿口径。

# Day 7 最终验收报告

> 验收日期：2026-11-14
>
> 时区：Asia/Shanghai
>
> 验收性质：文档整理与结果记录。只读取代码、依赖、Git 状态和既有测试报告，未修改业务代码、配置、迁移或依赖。
>
> 验收结论：**通过，存在非阻塞后续事项。**

## 1. 验收范围

本报告汇总 Day 7 实际完成的工作、关键验证结果、后端完整测试记录以及已知 warning，作为 Day 7 最终验收依据。

主要记录来源：

- `项目报告/2026-11/DAY7_LINT_AND_GENERATION_SCRIPT_CHECK_REPORT.md`
- `项目报告/2026-11/DAY6_OPENAPI_CONTRACT_FIX_REPORT.md`
- `项目报告/2026-11/DAY6_REMAINING_ISSUES_FIX_REPORT.md`
- 当前依赖锁定文件和只读运行结果

## 2. 本日完成的工作

### 2.1 修复 Lint 隐式写盘和 Windows 行尾问题

确认根目录 `bun run lint` 原先会执行：

```text
biome check --write --unsafe
```

该命令存在两个副作用：

- 检查命令会自动写回文件，并允许 unsafe 修复。
- Biome 默认使用 LF，而当前 Windows 工作区使用 CRLF，可能批量改变物理行尾。

已完成：

- 将 `lint` 改为只读检查。
- 新增显式 `bun run format` 写入入口。
- 将 Biome 设置为跨平台 `lineEnding: "auto"`。
- 排除生成文件 `frontend/openapi.json`，避免生成物触发源码格式错误。

本次只调整检查与格式化工具体验，不涉及业务行为。

### 2.2 核对 OpenAPI Client 生成流程

确认生成脚本继续使用 `FASTAPI_ENV=development`。development 模式会读取顶层 `.env`，其中模板占位密钥会产生 `UserWarning`，但不会阻止 OpenAPI 生成。

验证结果：

- OpenAPI 生成退出码为 0。
- 生成 JSON 可以正常解析。
- 输出大小为 39,387 bytes。
- 当前生成结果与前端现有 `openapi.json` 结构一致。

按要求未为消除该 warning 修改 `.env`、环境配置或默认密钥保护。

### 2.3 检查 `.env` 隐私与凭据风险

对根目录 `.env`、`frontend/.env`、`backend/.env.test` 和 `backend/.env.test.example` 做了只读分类检查，未输出任何密钥原文。

结论：

- 根目录 `.env` 未发现真实 API Key、Token、私钥、个人邮箱、手机号或外部 API 地址。
- `.env` 中的密钥、密码和邮箱均为模板占位值或 `example.com` 示例值。
- `.env` 的 24 个历史版本未发现隐私或真实凭据模式。
- 根目录 `.env` 当前仍被 Git 跟踪且未被忽略，存在未来误提交真实凭据的结构性风险。
- `backend/.env.test` 未跟踪且已被忽略，包含本地测试密码，未发现其进入 Git。

### 2.4 完成 Frontend、OpenAPI 与集成验证

已完成的验证包括：

- 根目录只读 lint。
- 显式 format 无改动验证。
- Windows 行尾保持验证。
- OpenAPI JSON 生成与结构一致性验证。
- OpenAPI 契约断言。
- 前端生产构建。
- 配置 JSON 解析。
- 本次修改文件范围的空白检查。

### 2.5 整理 Day 7 验收材料

已将 Lint、生成脚本、环境 warning 和 `.env` 检查结果记录到专项报告，并在本报告中汇总最终验收结论。

## 3. 后端完整测试结果

### 3.1 完整隔离测试

执行命令：

```text
uv run python scripts/run_isolated_tests.py
```

最终结果：

```text
137 passed, 2 warnings in 19.77s
```

总覆盖率：

```text
93%
```

关键覆盖率记录：

| 模块 | 覆盖率 |
| --- | --- |
| `app/models.py` | 98% |
| `app/api/device_errors.py` | 97% |
| Device routes | 95% |
| DeviceCategory routes | 100% |

结论：**后端 137 项测试全部通过。**

该结果是本轮验收采用的完整隔离测试实测记录。完整测试使用隔离测试数据库运行，不应以开发数据库代替。

### 3.2 OpenAPI 专项测试

专项测试结果：

```text
13 passed, 2 warnings in 1.19s
```

覆盖内容包括：

- Device 和 DeviceCategory 操作存在性。
- Operation ID 唯一性。
- Bearer Security 声明。
- 401、403、404、409、422 响应契约。
- Update nullable 语义。
- DevicePublic required 字段。
- `device_code` 查询长度限制。
- `category_ids` 更新语义说明。

### 3.3 后端运行时行为

已确认关键行为保持不变：

- Device 非空字段显式传 null 仍返回 422。
- `responsible_user_id=null` 仍可解除负责人。
- 省略 `category_ids` 仍保留已有分类。
- `category_ids=[]` 仍清空分类。
- DeviceCategory `description=null` 仍允许。
- 业务错误状态码和文案未改变。
- DevicePublic 返回结构未改变。

## 4. 关键验证命令及执行结果

| 命令 | 执行结果 |
| --- | --- |
| `uv run python scripts/run_isolated_tests.py` | `137 passed, 2 warnings in 19.77s`；覆盖率 93% |
| `uv run pytest tests/api/test_openapi_contract.py ... -q` | `13 passed, 2 warnings in 1.19s` |
| `bun run lint` | 通过；`Checked 72 files`；`No fixes applied`；退出码 0 |
| `bun run format` | 通过；`Checked 72 files`；`No fixes applied`；退出码 0 |
| `bun run --filter frontend build` | 通过；Vite 转换 2,504 个模块 |
| `FASTAPI_ENV=development uv run python scripts/generate_openapi.py` | 退出码 0；JSON 可解析；39,387 bytes |
| OpenAPI 结构比较 | `OPENAPI_STRUCTURALLY_EQUAL=true` |
| 10 项无数据库 OpenAPI 断言 | 全部通过 |
| `git diff --check`（本次修改范围） | 通过 |
| 配置 JSON 解析 | 根、前端和服务配置均可解析 |
| Ruff | `All checks passed!` |
| 格式检查 | `7 files already formatted` / 相关文件无格式改动 |
| Mypy | `Success: no issues found in 7 source files` |

## 5. Starlette 弃用警告

### 5.1 当前警告

当前依赖环境：

```text
Starlette 1.3.1
httpx 0.28.1
```

只读导入 `starlette.testclient` 时出现：

```text
StarletteDeprecationWarning:
Using `httpx` with `starlette.testclient` is deprecated;
install `httpx2` instead.
```

原因：

- Starlette TestClient 已优先使用 `httpx2`。
- 当前环境未安装 `httpx2`，因此回退到 `httpx`。
- 回退路径仍可工作，但被标记为弃用。

### 5.2 影响判断

该 warning 不阻塞当前测试和构建：

- 137 项后端测试全部通过。
- 13 项 OpenAPI 专项测试通过。
- 前端生产构建通过。
- 警告没有改变 API 契约或运行行为。

风险等级：**Low，依赖维护事项。**

### 5.3 后续处理建议

1. 不 suppression、不全局忽略该 warning，保留其在依赖迁移清单中。
2. 在下一依赖维护窗口评估安装 `httpx2`，并通过 `uv` 正常更新锁文件。
3. 迁移前确认 FastAPI TestClient、Starlette 版本和 `httpx2` 兼容性。
4. 迁移后运行完整隔离测试、OpenAPI 专项测试和前端构建。
5. 当前业务代码没有直接 `import httpx` 的使用点，后续可重新评估测试环境对 `httpx` 的直接依赖。
6. 在迁移完成前，CI 不应把该 warning 误判为功能失败；如设置 warning gate，应明确排除并跟踪该已知项。

## 6. 尚未解决的问题

以下事项均为非阻塞事项，不影响 Day 7 功能验收：

1. **Starlette/httpx 弃用警告待迁移。** 当前测试通过，但需要在后续依赖维护窗口评估 `httpx2`。
2. **根目录 `.env` 仍被 Git 跟踪。** 当前没有发现个人隐私或真实 API Key，但未来写入真实值会直接进入版本历史。建议后续改为提交 `.env.example`，忽略本地 `.env`。
3. **`packages/react-email/package.json` 仍使用 unsafe 写盘 lint。** 它不在根 `bun run lint` 当前链路内，建议后续复用前端 lint/format 分离方案。
4. **完整后端测试依赖隔离 PostgreSQL。** `tests/conftest.py` 的自动数据库 fixture 需要测试数据库可用；本次验收采用已记录的 `137 passed` 完整隔离测试结果，未以开发数据库替代。
5. **`backend/app/frontend` 属于构建产物。** 干净工作区在未执行前端构建前可能出现静态目录提示；部署流程应保持“先构建前端，再启动后端”的顺序。

## 7. 验收结论

Day 7 的 Lint、生成脚本、OpenAPI、前端构建和后端完整测试均达到验收条件。

最终判定：

```text
PASS WITH NON-BLOCKING FOLLOW-UPS
```

本报告只整理和记录，没有修改业务代码、配置、迁移或依赖。
