# 公开版 v0.1.0 全新克隆验收报告

> 验收日期：2026-12-23（Asia/Shanghai）
>
> 分支：`codex/v0.1.0-public-presentation`
>
> 目标：从公开候选提交建立不含本机凭据和旧工作区文件的新克隆，按 README 启动并完成核心流程与质量检查。

## 1. 结论

`v0.1.0` 本地展示入口在新克隆中可运行，设备生命周期核心流程可以完成，后端、前端、构建、浏览器流程和迁移检查均通过。

本次验收成功建立了以下交付闭环：

1. 新克隆不含 `.env`、`frontend/.env` 和 `backend/.env.test`；
2. Docker Compose 可以构建后端及内置前端；
3. PostgreSQL 可以从空库迁移到当前 head 并创建初始管理员；
4. 项目页面、健康接口、API 文档和 Mailpit 可访问；
5. 登录、创建设备、状态转换、软删除、回收站、恢复和权限场景可完成；
6. 229 项后端测试、9 项 Bun 测试、5 项 Playwright 测试和前端构建通过。

本结论只覆盖本地运行与自动化验收，不等于 M4 演示材料、M5 清理、M6 正式 Release 或生产部署已经完成。

## 2. 验收提交

完整功能检查在提交 `77dccf4b70a9b84e9ad4b960d56791849e53b6f9` 建立的新克隆中执行。

验收期间发现 Windows 自动换行转换会让 Git 对重新生成的 `frontend/src/routeTree.gen.ts` 产生伪修改提示。随后提交 `37e148e` 只增加以下规则：

```gitattributes
frontend/src/routeTree.gen.ts text eol=lf
```

该提交没有业务代码、依赖、数据库或测试语义变化。生产构建在 `37e148e` 上重新执行并通过，刷新 Git 文件状态索引后工作区干净。

## 3. 新克隆初始状态

测试目录是独立的临时克隆，来源为本地新建的公开展示分支，只检出该分支提交。

| 检查 | 结果 |
|---|---|
| 初始提交 | `77dccf4b70a9b84e9ad4b960d56791849e53b6f9` |
| 初始工作区 | 干净 |
| `.env` | 不存在 |
| `frontend/.env` | 不存在 |
| `backend/.env.test` | 不存在 |
| Python | 3.14.10 |
| uv | 0.13.7 |
| Bun | 1.4.4 |
| Docker 客户端与服务端 | 29.10.2 / 29.10.2 |

测试凭据只在本机临时目录随机生成。`.env`、`frontend/.env` 和 `backend/.env.test` 均被 `.gitignore` 命中，没有进入 Git。

## 4. 快速启动验收

按 [本地快速启动](../../docs/QUICKSTART.md) 的 Docker Compose 路径执行：

```text
docker compose build
docker compose run --rm backend bash scripts/prestart.sh
docker compose up -d --wait backend mailpit
```

| 检查 | 结果 |
|---|---|
| 镜像构建 | 成功，后端镜像和前端构建阶段完成 |
| 空库迁移 | 成功，迁移到 `e6b1c2d3f4a5` |
| 初始数据 | `Initial data created` |
| 数据库、后端、Mailpit 健康状态 | `Healthy` |
| 后端健康接口 | HTTP 200 |
| FastAPI 提供的项目页面 | HTTP 200 |
| API 文档 | HTTP 200 |
| Mailpit | HTTP 200 |
| Alembic head | `e6b1c2d3f4a5 (head)` |
| Alembic current | `e6b1c2d3f4a5 (head)` |

## 5. 自动化检查

### 5.1 前端

| 命令 | 结果 | 说明 |
|---|---|---|
| `bun ci` | 通过 | 安装 438 个包，锁文件可用于新克隆 |
| `bun test frontend/tests-bun` | 9 passed / 0 failed | 3 个测试文件，20 个断言 |
| `bunx tsc -p tsconfig.json --noEmit` | 通过 | TypeScript 检查无错误 |
| `bun run lint` | 通过 | Biome 检查 94 个文件，未自动修复 |
| `bun run build` | 通过 | 转换 2524 个模块；修复换行规则后重复执行仍通过 |

Windows 沙箱第一次执行 Biome 和 Vite 时无法加载 Windows 原生模块并返回 `spawn EPERM`。在沙箱外以同一命令重跑后通过，因此该现象记录为执行环境限制，不是项目失败。

### 5.2 后端隔离测试

在 `127.0.0.1:55433/app_test` 独立测试数据库中执行：

```text
..\.venv\Scripts\python.exe scripts\run_isolated_tests.py "Public v0.1.0 fresh clone verification"
```

结果：

- `229 passed`；
- 总覆盖率 `93%`；
- 测试耗时 25.38 秒；
- 测试前从空测试库执行全部 Alembic 迁移；
- 未使用开发数据库 `app`。

输出中有两项非失败警告：Starlette 对 `httpx` 测试客户端的弃用提示，以及 Windows 沙箱无法写 `.pytest_cache` 的权限提示。它们没有改变测试通过结果。

Ruff 检查通过。Mypy 和 Ty 本次不作为验收通过项：测试产生的 `pytest-cache-files-*` 目录在 Windows 沙箱中权限受限，导致额外类型检查无法读取完整目录；迁移、完整测试和运行时检查不受影响。

### 5.3 Playwright 真实浏览器流程

使用系统 Chrome 对 `http://localhost:8000` 的真实页面执行：

```text
bunx playwright test tests/devices.lifecycle.real.spec.ts --reporter=list
```

结果：`5 passed`，包含认证准备和以下 4 个场景：

1. 创建设备、软删除、回收站、恢复、状态转换和受控终态校验；
2. 批量删除遇到设备版本冲突时保留过期项并显示冲突；
3. 批量恢复必须确认并成功恢复两项设备；
4. 普通用户不能访问设备回收站。

## 6. 验收期间修复

| 问题 | 修复 | 验证 |
|---|---|---|
| README 保留模板主体 | M2 重写为项目主页 | 本地链接检查通过 |
| 报告目录显示 PowerShell 表达式和本机路径 | 新增确定性目录生成脚本并重新生成 68 份报告清单 | 连续生成两次哈希一致，Ruff 通过 |
| 演示入口把隔离测试端口当成日常端口 | 改为 `5173`、`8000` 并解释测试端口 | 新克隆实际运行通过 |
| 开发文档错误描述 `.env` 被跟踪 | 改为由 `.env.example` 创建并被忽略 | `git check-ignore` 命中三类本地环境文件 |
| Windows 自动换行造成生成文件伪修改 | 为 `routeTree.gen.ts` 固定 LF | 修复提交后重新构建通过，Git 工作区干净 |

## 7. 未完成事项边界

本次没有生成最终截图、视频和项目架构图片，没有形成 M5 最终删除清单，没有启用 GitHub Issues、创建 Milestone 或发布正式 `v0.1.0` Release。这些仍按顺序留给 M4-M6。

永久删除旧主工作副本中的文件没有得到确认，本次没有执行。
