# Day 4 邮件模板编码修复报告

## 文档信息

| 项目 | 内容 |
|---|---|
| 项目 | 工业设备智能运维管理平台 |
| 日期 | 2026-11-10 |
| 当前分支 | `master` |
| 当前 HEAD | `aabb90126964a164e02aff39e7c385bb0598236d` |
| 修改范围 | `backend/app/utils.py` |
| 测试环境 | Windows、Python 3.14.10、隔离测试数据库 `app_test` |
| Git 操作 | 未执行 commit、push、reset 或 clean |

## 1. 问题现象

在 Windows 下执行完整隔离测试时，60 个测试中有 2 个失败：

- `tests/api/routes/test_login.py::test_recovery_password`
- `tests/api/routes/test_users.py::test_create_user_new_email`

两个测试都在 `backend/app/utils.py` 的 `render_email_template()` 读取 HTML 模板时失败。

错误类型：

```text
UnicodeDecodeError: 'gbk' codec can't decode byte 0x80
```

## 2. 根因

修改前实现：

```python
template_str = (
    Path(__file__).parent / "email-templates" / template_name
).read_text()
```

`Path.read_text()` 未指定编码时使用当前系统默认编码。Windows 中文环境的默认编码是 GBK，而邮件模板是 UTF-8，因此读取包含非 ASCII 字节的 HTML 时触发 `UnicodeDecodeError`。

问题不在模板内容，也不在邮件业务逻辑。

## 3. 模板编码检查

检查范围：

- `backend/app/email-templates/new_account.html`
- `backend/app/email-templates/reset_password.html`
- `backend/app/email-templates/test_email.html`

检查结果：

| 模板 | UTF-8 解码 | UTF-8 BOM | 仅 ASCII |
|---|---|---|---|
| `new_account.html` | 通过 | 无 | 否 |
| `reset_password.html` | 通过 | 无 | 否 |
| `test_email.html` | 通过 | 无 | 否 |

结论：

- 三个模板都是合法 UTF-8。
- 三个模板均无 BOM。
- 三个模板包含非 ASCII 字符。
- 不需要转换模板文件编码。
- 不需要修改模板内容。

## 4. 修改内容

修改文件：

```text
backend/app/utils.py
```

修改前：

```python
).read_text()
```

修改后：

```python
).read_text(encoding="utf-8")
```

修改原因：

- 显式声明模板编码。
- 消除 Windows 默认 GBK 解码行为。
- 保持与模板实际文件编码一致。
- 不依赖操作系统区域设置。

实际代码差异只有一行：

```diff
-    ).read_text()
+    ).read_text(encoding="utf-8")
```

## 5. 未修改内容

本次没有修改：

- 任何 HTML 邮件模板。
- 邮件主题、正文生成或发送逻辑。
- 邮件相关测试或断言。
- `backend/tests/conftest.py`。
- 数据库隔离方案。
- Alembic 配置或迁移。
- FastAPI 路由。
- User、Item 或其他业务模型。
- 生产 Compose。
- 其他无关文件。

## 6. 验证命令与结果

### 6.1 先运行两个失败测试

工作目录：

```text
backend
```

实际命令：

```powershell
uv run pytest tests/api/routes/test_login.py::test_recovery_password tests/api/routes/test_users.py::test_create_user_new_email -q
```

结果：

```text
2 passed, 7 warnings in 0.55s
```

两个原先失败的测试都已通过。

### 6.2 再运行完整隔离测试入口

实际命令：

```powershell
uv run python scripts/run_isolated_tests.py
```

测试入口安全输出：

```text
[db-isolation] host=127.0.0.1 port=5433 database=app_test
```

未输出数据库密码、完整数据库 URL 或 JWT Token。

Alembic 在测试数据库中执行成功，随后完整测试结果：

```text
collected 60 items
60 passed, 87 warnings in 10.58s
```

测试分布：

| 测试文件 | 结果 |
|---|---|
| `tests/api/routes/test_items.py` | 11 passed |
| `tests/api/routes/test_login.py` | 9 passed |
| `tests/api/routes/test_private.py` | 1 passed |
| `tests/api/routes/test_users.py` | 27 passed |
| `tests/crud/test_user.py` | 10 passed |
| `tests/test_database_isolation.py` | 2 passed |

覆盖率结果：

```text
TOTAL 570 statements, 47 missed, 92% coverage
```

HTML coverage 报告已生成到测试脚本配置的 `backend/htmlcov/`。

## 7. 测试警告

完整测试仍产生以下警告，均不影响本次编码修复结果：

1. Starlette TestClient 与 httpx 的弃用警告。
2. 开发配置中的占位密钥警告。
3. 后端前端静态目录尚未构建的警告。
4. 测试 JWT HMAC 密钥长度不足的警告。

本报告不记录任何警告中可能出现的配置值或令牌值。这些警告不属于本次邮件模板编码修复范围。

## 8. 静态检查

对 `backend/app/utils.py` 执行 Ruff：

```text
All checks passed!
```

`git diff --check` 未发现空白错误，仅有已有文件的 LF/CRLF 提示。

## 9. Git 与文件范围审查

本次唯一业务代码修改：

```text
M backend/app/utils.py
```

确认未修改模板：

```text
git diff --name-only -- backend/app/email-templates
```

输出为空。

工作区中还存在的其他修改和未跟踪文件属于此前数据库隔离、计划、报告或 IDE 配置工作，未在本次编码修复中改动。

本次未执行：

- Git commit。
- Git push。
- Git reset。
- Git clean。
- Git 历史重写。

## 10. 结论

编码问题已按最小范围修复。

- 模板实际编码为 UTF-8。
- 读取逻辑已显式指定 UTF-8。
- 两个失败测试已通过。
- 完整隔离测试 60 项全部通过。
- 数据库隔离方案、模板内容、业务逻辑和测试预期均未改变。

可以提交人工审核。
