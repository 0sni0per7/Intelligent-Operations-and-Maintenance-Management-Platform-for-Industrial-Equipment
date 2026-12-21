# Day 8 真实后端与浏览器联调验收报告

> 验收日期：2026-11-25
>
> 验收环境：隔离 PostgreSQL、真实 FastAPI、真实前端 Vite、系统 Chrome
>
> 最终结论：**隔离真实环境验收通过**

## 1. 验收目标

本次验收使用真实数据库、真实认证、真实前后端进程和真实浏览器，验证 Day 8 设备列表的完整调用链：

```text
React 页面
  -> 生成的 API Client
  -> FastAPI 路由
  -> CRUD
  -> 隔离 PostgreSQL app_test
```

本次不使用 Playwright 请求拦截，不构造模拟 API 响应。

## 2. 环境与隔离边界

| 项目 | 实际配置 |
|---|---|
| 数据库 | `127.0.0.1:5433/app_test` |
| 数据库容器 | `compose.test.yml` 中的 `db-test` |
| FastAPI | `127.0.0.1:18000` |
| 前端 | `http://localhost:5173` |
| 浏览器 | 本机系统 Google Chrome |
| 主开发数据库 | 未启动、未修改 |
| 根目录 `.env` | 未修改 |
| Git 写操作 | 未执行 |

测试环境和测试账号仅通过当前进程环境变量注入，没有写入 `.env`。

## 3. 数据库准备

隔离数据库使用的 Alembic 版本：

```text
b7d4e9f2a1c3
```

已存在的真实表包括：

```text
alembic_version
device
device_category
device_category_link
item
user
```

通过真实 API 创建了：

- 105 个设备分类。
- 31 台设备。
- 一个仅用于本次验收的超级管理员。
- 普通用户测试通过公开注册接口临时创建。

## 4. 真实 API 断言

执行结果：

| 检查项 | 结果 |
|---|---|
| 登录并获取 Token | 通过 |
| 当前用户为 superuser | 通过 |
| 设备总数 | 31 |
| 第一页 `skip=0&limit=10` | 10 条 |
| 第二页 `skip=10&limit=10` | 10 条 |
| 最后一页 `skip=30&limit=10` | 1 条 |
| `limit=25` | 25 条 |
| `status=in_service` | 6 条，全部状态正确 |
| 分类筛选 | 21 条，分类关联正确 |
| 状态与分类组合筛选 | 6 条 |
| `device_code=EQ-00` | 1 条 |
| 带前后空格的 `EQ-00` | 1 条 |
| 精确匹配 `EQ-0` | 0 条，没有前缀误匹配 |
| 分类第一页 `limit=100` | 100 条 |
| 分类第二页 `skip=100` | 5 条 |

最终结果：

```text
api assertions passed
```

## 5. 真实浏览器验收

使用 Playwright、系统 Chrome、真实 Vite、真实 FastAPI 和真实数据库执行。

| 浏览器检查 | 结果 |
|---|---|
| 超级管理员登录 | 通过 |
| `/devices` 页面加载 | 通过 |
| 服务端分页总数显示 | 通过 |
| 下一页请求 `skip=10` | 通过 |
| 每页 25 条请求 `limit=25` | 通过 |
| 105 个分类全部加载并可选 | 通过 |
| 状态筛选 | 通过 |
| 分类筛选 | 通过 |
| 设备编号 300ms debounce 与精确匹配 | 通过 |
| 无匹配结果空态 | 通过 |
| 普通用户可访问 Devices | 通过 |
| 普通用户不显示操作控件 | 通过 |
| 移动端页面无整体横向溢出 | 通过 |

Playwright 结果：

```text
5 passed
```

移动端使用 `390 x 844` 视口人工检查截图：

- 标题、筛选器和表格正常显示。
- 页面本身没有横向溢出。
- 表格保持项目既有的容器内横向内容布局。
- 开发模式下的 TanStack Devtools 浮层不参与生产页面判断。

## 6. 测试基础设施改进

本次新增 `frontend/tests/devices.real.spec.ts`。

该测试：

- 默认跳过，只有设置 `DAY8_REAL_E2E=1` 才执行。
- 要求显式提供隔离后端地址。
- 覆盖分页、筛选、编号精确匹配、普通用户权限和移动端布局。
- 使用系统 Chrome 时可通过 `PLAYWRIGHT_USE_SYSTEM_CHROME=1` 启用。

同时修正了 Biome 对 Playwright 生成目录的误扫描：

- 排除 `test-results`。
- 排除 `playwright-report`。
- 排除 `blob-report`。
- 排除 `playwright/.auth`。
- 排除 `playwright/.cache`。

本次生成的认证状态和测试结果已在验收结束后删除，避免临时 Token 留在工作区。

## 7. 已执行验证

### 7.1 TypeScript

执行目录：`frontend/`

```text
bunx tsc -p tsconfig.build.json
```

结果：通过，无诊断输出。

### 7.2 前端 Lint

执行目录：`frontend/`

```text
bun run lint
```

结果：

```text
Checked 80 files in 58ms. No fixes applied.
```

### 7.3 Bun 测试

执行目录：`frontend/`

```text
bun test tests-bun
```

结果：`3 pass / 0 fail`。

### 7.4 邮件包 Lint

执行目录：`packages/react-email/`

```text
bun run lint
```

结果：

```text
Checked 11 files in 12ms. No fixes applied.
```

### 7.5 真实 Playwright 验收

执行目录：`frontend/`

```text
bunx playwright test tests/devices.real.spec.ts --project=chromium --reporter=line
```

结果：`5 passed`。

## 8. 未执行项

- 未运行完整 Playwright 套件。其余用例涉及其他业务模块和 Mailpit，不属于本次 Day 8 只读设备列表验收范围。
- 未重新运行完整后端 Pytest 套件。隔离库当前保留了本次真实联调数据，直接运行会混入既有数据生命周期；本次使用真实 API 断言和真实浏览器验收覆盖目标链路。
- 未执行设备创建、编辑、删除或详情页开发。
- 未修改数据库模型、迁移、OpenAPI 或生成 Client。
- 未执行 Git add、commit、push、reset、restore 或 clean。

## 9. 环境恢复

验收结束后：

- FastAPI 已停止。
- Vite 已停止。
- `db-test` 容器已停止。
- `5173`、`5433`、`18000`、`8000`、`8025` 均无本次启动的监听进程。
- `app_test` 数据卷保留，便于后续复查。
- Playwright 临时认证状态和测试结果已删除。

## 10. 最终结论

Day 8 设备列表已经通过真实后端、真实数据库、真实认证和真实浏览器联调。

此前记录的环境阻塞已经通过隔离环境解决：

```text
空开发数据库 + Windows 保留端口
-> 独立 app_test 数据库 + 非保留端口 18000
```

因此当前可以正式记录：

**Day 8 设备只读列表在隔离真实环境中验收通过。**

该结论不等同于生产环境验收，也不自动授权设备写操作开发。下一步应回到归档数据模型设计，优先确认 `Archive` 与 `ArchiveVersion` 的分离方案以及 RPO/RTO 决策。
