# Day 7 Lint 与生成脚本专项检查报告

> 检查日期：2026-11-14
>
> 时区：Asia/Shanghai
>
> 范围：根目录 `bun run lint`、前端 Biome 配置、OpenAPI Client 生成入口及其环境 warning。
>
> 结论：两个现象均存在。Lint 隐式写盘和 Windows 行尾变化问题已修复；development 配置 warning 属于预期行为，按要求未修改环境配置。

## 1. 总结

| 检查项 | 是否存在 | 实际原因 | 本次处理 |
| --- | --- | --- | --- |
| `bun run lint` 使用 `--write --unsafe` 并可能改变 Windows 行尾 | 是 | 前端 lint 直接执行 `biome check --write --unsafe`；Biome 默认输出 LF，而本机 Git 配置为 `core.autocrlf=true`，工作区文件为 CRLF | 已拆分只读 `lint` 与显式 `format`；增加跨平台 `lineEnding=auto`；排除生成的 `openapi.json` |
| 生成脚本使用 development 配置并产生 warning | 是 | 生成脚本显式设置 `FASTAPI_ENV=development`；顶层 `.env` 仍使用模板占位密钥，配置校验在 development 下发出 `UserWarning` | 按当前要求保留 development 配置和 warning，不削弱默认密钥保护 |

## 2. Lint 问题

### 2.1 原实现

修改前，前端脚本为：

```text
biome check --write --unsafe --no-errors-on-unmatched --files-ignore-unknown=true ./
```

位置：`frontend/package.json`。

该命令虽然名为 `lint`，但同时具备以下副作用：

- `--write` 会写回所有可修复文件。
- `--unsafe` 允许执行不保证语义等价的自动修复。
- Biome CLI 默认 `lineEnding=lf`。

### 2.2 行尾变化原因

本机检查结果：

```text
core.autocrlf=true
i/lf    w/crlf  attr/text=auto  frontend/package.json
i/lf    w/crlf  attr/text=auto  frontend/biome.json
i/lf    w/crlf  attr/text=auto  frontend/src/main.tsx
```

Git 索引使用 LF，Windows 工作区使用 CRLF。Biome 默认要求 LF 且命令允许写盘，因此原有的 `lint` 会把工作区文件批量改成 LF。Git 在 `text=auto` 下可能不显示内容 diff，但物理行尾已经改变，容易造成编辑器、脚本和后续补丁噪音。

进一步验证表明，即使移除 `--write`，原配置仍会在 Windows 上报告大量格式错误：

```text
Checked 73 files
Found 68 errors
No fixes applied
```

这些错误主要来自 CRLF 与 Biome 默认 LF 不一致。

### 2.3 修复内容

| 文件 | 修改 |
| --- | --- |
| `frontend/package.json` | `lint` 改为纯检查；新增 `format` 作为显式写盘入口 |
| `package.json` | 新增根目录 `bun run format` 转发命令 |
| `frontend/biome.json` | 设置 `formatter.lineEnding=auto`；排除生成的 `**/openapi.json` |

修改后的命令：

```text
lint   -> biome check
format -> biome check --write --unsafe
```

`lineEnding=auto` 使 Windows 接受 CRLF、Linux/CI 接受 LF，避免为了本机行尾强制改变仓库格式。

`frontend/openapi.json` 是 `.gitignore` 中的生成输入文件，不应参与源码格式检查。排除后，生成脚本末尾原有的 `bun run lint` 会执行只读验证，不再被生成文件自身的压缩格式阻塞。

`scripts/generate-client.sh` 本次未修改；其末尾调用的 `bun run lint` 已自动继承新的只读行为。

## 3. 生成脚本环境 Warning

### 3.1 复现结果

执行：

```text
FASTAPI_ENV=development uv run python scripts/generate_openapi.py
```

实际结果：

```text
EXIT_CODE=0
UserWarning: The value of SECRET_KEY is "changethis"
UserWarning: The value of DATABASE_URL password is "changethis"
UserWarning: The value of FIRST_SUPERUSER_PASSWORD is "changethis"
JSON parse: OK
Bytes: 39387
```

生成结果有效，warning 不是生成失败。

### 3.2 原因

- `scripts/generate-client.sh:7` 显式设置 `FASTAPI_ENV=development`。
- 顶层 `.env` 仍保留模板占位密钥。
- `backend/app/core/config.py:68-75` 的 `_check_default_secret()` 在 development 下使用 `warnings.warn()`。
- 在非 development 配置下，同一检查会直接抛出 `ValueError`，这是有意的 fail-closed 行为。

因此 warning 是开发配置校验的预期输出，不是环境变量未加载、配置名称错误或生成脚本异常。

### 3.3 当前处理与后续选项

按本次要求，没有为了消除 warning 修改 `.env`、`FASTAPI_ENV` 或默认密钥校验。

后续如需清理 warning，建议按优先级选择：

1. 在本地开发 `.env` 中使用非模板、强度足够的开发密钥和本地数据库密码。
2. 为生成任务提供独立且满足配置约束的环境文件。
3. 如 CI 需要严格无 warning 输出，单独定义生成任务的 warning 策略。

不建议使用 `warnings.filterwarnings()` 全局屏蔽，也不建议删除生产环境的默认密钥校验。

## 4. 验证结果

| 验证 | 结果 |
| --- | --- |
| `bun run lint` | 通过；`Checked 72 files`，`No fixes applied` |
| `bun run format` | 通过；`Checked 72 files`，`No fixes applied` |
| 执行后行尾抽查 | 样例文件仍为 `w/crlf` |
| OpenAPI JSON 生成 | 退出码 0；JSON 可解析；输出 39,387 bytes |
| 当前生成结果与前端输入 | 结构比较结果为 `OPENAPI_STRUCTURALLY_EQUAL=true` |
| OpenAPI 契约断言 | 直接执行测试模块中 10 项无数据库断言，全部通过 |
| 前端生产构建 | 通过；Vite 转换 2,504 个模块 |
| JSON 配置解析 | `package.json`、`frontend/package.json`、`frontend/biome.json` 均可解析 |
| 本次修改文件空白检查 | `git diff --check` 通过 |

### 4.1 完整 pytest 的限制

执行：

```text
uv run pytest tests/api/test_openapi_contract.py -q
```

测试启动后超过两分钟无输出，进程停在测试启动阶段并已人工中止。`backend/tests/conftest.py` 的自动 `db` fixture 会连接隔离 PostgreSQL；因此本次未完成完整 pytest。

为排除代码层风险，已直接执行同一 `test_openapi_contract.py` 中的 10 项纯 OpenAPI 断言，全部通过。完整 pytest 仍需在 `127.0.0.1:5433/app_test` 可用后重跑。

## 5. 本次修改文件

```text
package.json
frontend/package.json
frontend/biome.json
项目报告/2026-11/DAY7_LINT_AND_GENERATION_SCRIPT_CHECK_REPORT.md
```

工作区中原有的后端、Client、配置和其他报告改动均保留，未执行 Git add、commit、reset、clean 或 push。

## 6. 残余事项

1. `packages/react-email/package.json` 仍使用相同的 `--write --unsafe` lint 命令。它不在根 `bun run lint` 的当前执行链路内，但未来可复用本次的 lint/format 分离方案。
2. 仓库级 `git diff --check` 仍会报告既有 `frontend/src/client/sdk.gen.ts` 中的尾随空格；本次修改的三个源码文件范围检查通过。
3. 完整后端 pytest 需要先启动隔离测试数据库。
