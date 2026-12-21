# Day 6 Phase 3B-1：设备管理 API 路由实施报告

> 实施日期：2026-11-13
>
> 范围：Device/DeviceCategory API 路由、共享异常映射、路由注册和 API 测试。
>
> 结果：API 专项测试 27 passed；完整隔离测试 124 passed；总覆盖率 93%。

## 1. 新增和修改文件

| 状态 | 文件 | 说明 |
|---|---|---|
| 新增 | `backend/app/api/device_errors.py` | Device CRUD 领域异常到 HTTPException 的共享映射 |
| 新增 | `backend/app/api/routes/devices.py` | Device CRUD API |
| 新增 | `backend/app/api/routes/device_categories.py` | DeviceCategory CRUD API |
| 修改 | `backend/app/api/main.py` | 注册 Device 和 DeviceCategory 路由 |
| 新增 | `backend/tests/api/routes/test_devices.py` | Device API 与权限测试 |
| 新增 | `backend/tests/api/routes/test_device_categories.py` | DeviceCategory API 与权限测试 |
| 新增 | `DAY6_DEVICE_API_IMPLEMENTATION_REPORT.md` | 本报告 |

没有修改：

- `backend/app/models.py`
- `backend/app/crud.py`
- Alembic migration
- 认证依赖
- 前端代码或生成 Client
- Docker、Compose、CI

## 2. API 清单

所有路径均挂载在根应用已有的 `/api/v1` 前缀下。

### 2.1 Device

| 方法 | 完整路径 | 请求 | 响应 |
|---|---|---|---|
| GET | `/api/v1/devices/` | Query 参数 | `DevicesPublic` |
| GET | `/api/v1/devices/{device_id}` | UUID path | `DevicePublic` |
| POST | `/api/v1/devices/` | `DeviceCreate` | `DevicePublic` |
| PUT | `/api/v1/devices/{device_id}` | `DeviceUpdate` | `DevicePublic` |
| DELETE | `/api/v1/devices/{device_id}` | UUID path | `Message` |

实现位置：`backend/app/api/routes/devices.py:23-114`。

### 2.2 DeviceCategory

| 方法 | 完整路径 | 请求 | 响应 |
|---|---|---|---|
| GET | `/api/v1/device-categories/` | Query 参数 | `DeviceCategoriesPublic` |
| GET | `/api/v1/device-categories/{category_id}` | UUID path | `DeviceCategoryPublic` |
| POST | `/api/v1/device-categories/` | `DeviceCategoryCreate` | `DeviceCategoryPublic` |
| PUT | `/api/v1/device-categories/{category_id}` | `DeviceCategoryUpdate` | `DeviceCategoryPublic` |
| DELETE | `/api/v1/device-categories/{category_id}` | UUID path | `Message` |

实现位置：`backend/app/api/routes/device_categories.py:22-108`。

## 3. 列表与筛选

### 3.1 Device

支持：

- `skip`：默认 0，最小 0。
- `limit`：默认 100，范围 1-100。
- `status`：可选 `DeviceStatus`。
- `category_id`：可选 UUID。
- `responsible_user_id`：可选 UUID。
- `device_code`：可选精确编号。

路由只解析参数并调用 `crud.list_devices()`。编号规范化和分类去重逻辑继续由 CRUD 负责。

### 3.2 DeviceCategory

支持：

- `skip`：默认 0，最小 0。
- `limit`：默认 100，范围 1-100。

未增加分类名称搜索。

## 4. 权限验证

### 4.1 读取

所有 Device/Category 读取接口要求 `CurrentUser`。

当前 `CurrentUser` 依赖：

- 校验 JWT；
- 查询 User；
- 检查 `is_active=True`。

因此匿名用户不能读取，普通 active 用户和管理员均可读取。

### 4.2 写入

所有创建、更新、删除接口使用：

```python
dependencies=[Depends(get_current_active_superuser)]
```

结果：

- 匿名用户：401；
- active 普通用户：403；
- superuser：允许执行。

没有新增或重复实现认证依赖。

## 5. 异常映射

共享映射位置：`backend/app/api/device_errors.py:15-41`。

| 领域异常 | HTTP | detail |
|---|---:|---|
| `DeviceCodeConflict` | 409 | `Device code already exists` |
| `ResponsibleUserUnavailable` | 422 | `Responsible user does not exist or is inactive` |
| `DeviceCategoriesNotFound` | 422 | `One or more device categories do not exist` |
| `DeviceCategoryInUse` | 409 | `Device category is still referenced by devices` |
| `DeviceCategoryNameConflict` | 409 | `Device category name already exists` |

路由直接返回：

- Device 不存在：404，`Device not found`
- Category 不存在：404，`Device category not found`

未知异常和未知 IntegrityError 不被 API 层捕获，不转换为 409 或吞掉。

## 6. CRUD 复用

API 路由直接调用：

- `crud.list_devices`
- `crud.get_device`
- `crud.create_device`
- `crud.update_device`
- `crud.delete_device`
- `crud.list_device_categories`
- `crud.get_device_category`
- `crud.create_device_category`
- `crud.update_device_category`
- `crud.delete_device_category`

API 层没有重复实现：

- 编号规范化；
- 唯一性检查；
- 负责人 active 校验；
- 分类存在性检查；
- 分类同步；
- Category 引用检查；
- 事务 commit/rollback。

## 7. 路由注册

`backend/app/api/main.py` 已导入并注册：

```python
api_router.include_router(devices.router)
api_router.include_router(device_categories.router)
```

没有在路由中重复 `/api/v1`。

## 8. API 测试

### 8.1 Device API

`backend/tests/api/routes/test_devices.py` 新增 15 个测试，覆盖：

- 匿名读取 401；
- normal user 读取 200；
- 状态、分类、负责人、编号联合过滤；
- 分页边界 422；
- 详情和 404；
- 匿名创建 401；
- normal user 创建 403；
- superuser 创建成功；
- 编号自动大写；
- DeviceCodeConflict 409；
- inactive 负责人 422；
- 不存在的分类 422；
- superuser 更新成功；
- normal user 更新 403 和不存在 404；
- normal user 删除 403、superuser 删除成功；
- 删除不存在 404。

### 8.2 DeviceCategory API

`backend/tests/api/routes/test_device_categories.py` 新增 12 个测试，覆盖：

- 匿名列表 401；
- normal user 列表 200 和分页；
- normal user 创建 403；
- superuser 创建成功和名称 trim；
- 分类名称冲突 409；
- 详情和 404；
- superuser 更新成功；
- 更新为重复名称 409；
- normal user 更新 403 和不存在 404；
- superuser 删除未引用分类；
- normal user 删除 403 和不存在 404；
- 删除被引用分类 409。

## 9. 实际执行命令和结果

### 9.1 TDD RED

```text
uv run pytest tests/api/routes/test_devices.py tests/api/routes/test_device_categories.py -q
```

路由实现前结果：

```text
27 failed
```

失败原因是新路径尚未注册。由于根应用配置了不存在的前端静态目录，未匹配路径最终触发静态目录错误，而不是稳定的 404；路由实现后问题消失。

### 9.2 API 专项测试

```text
uv run pytest tests/api/routes/test_devices.py tests/api/routes/test_device_categories.py -q
```

结果：

```text
27 passed, 2 warnings in 4.07s
```

### 9.3 完整隔离测试

```text
uv run python scripts/run_isolated_tests.py
```

结果：

```text
124 passed, 2 warnings in 17.78s
```

总覆盖率：

```text
93%
```

关键文件覆盖率：

- `app/api/routes/device_categories.py`：100%
- `app/api/routes/devices.py`：95%
- `app/api/device_errors.py`：93%
- `app/crud.py`：95%

### 9.4 静态检查

Ruff：

```text
All checks passed!
```

格式：

```text
6 files formatted/checked successfully
```

Mypy：

```text
Success: no issues found in 6 source files
```

## 10. 开发数据库隔离

isolated runner 输出：

```text
host=127.0.0.1 port=5433 database=app_test
```

测试 fixture 会再次校验实际连接数据库名。没有连接或写入开发数据库，没有删除或重建 Docker 数据卷。

## 11. 未解决问题和风险

| 项目 | 状态/风险 |
|---|---|
| 前端 API Client | 按本阶段要求未生成，Phase 3B 后需执行 `bash ./scripts/generate-client.sh` |
| FastAPI TestClient 弃用 warning | 现有依赖提示，不影响本次 API |
| 缺少 `backend/app/frontend` 目录 warning | 现有应用静态目录配置提示 |
| 未映射的未知异常 | 按设计向上抛出，避免误映射 |
| POST 成功状态码 | 保持项目现有 200，不使用 201 |

没有发现需要修改模型、CRUD、迁移或数据库结构的阻塞问题。

## 12. 范围合规

- 未修改 Device/Category 模型。
- 未修改 CRUD 业务逻辑。
- 未修改 Alembic migration。
- 未修改认证依赖。
- 未修改前端或生成 Client。
- 未修改 Docker、Compose 或 CI。
- 未执行 Git 写操作。
- 未删除任何文件、容器或数据卷。

本阶段停止，等待人工审核。
