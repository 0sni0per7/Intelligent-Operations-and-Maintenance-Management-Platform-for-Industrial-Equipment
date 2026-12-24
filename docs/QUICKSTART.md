# 本地快速启动

本页以公开默认分支为准。命令中的本机管理员账号、密码和密钥只用于本地运行，不得写入 Git。

## 1. 准备条件

### 方式 A：Docker Compose

只需要安装 Git 和 Docker Desktop。Docker Desktop 需要能够运行 Linux 容器。

### 方式 B：本地开发

需要 Git、Docker Desktop、Python 3.14、`uv` 和 Bun 1.4。后端依赖由 `uv` 管理，前端依赖由 Bun 管理。

## 2. 获取公开代码

```bash
git clone --branch codex/device-lifecycle-public-snapshot \
  https://github.com/0sni0per7/Intelligent-Operations-and-Maintenance-Management-Platform-for-Industrial-Equipment.git
cd Intelligent-Operations-and-Maintenance-Management-Platform-for-Industrial-Equipment
```

如果仓库以后把该快照分支调整为其他默认分支，直接克隆默认分支即可。以 GitHub 页面当前显示的默认分支和根 README 为准。

## 3. 创建本地环境文件

Windows PowerShell：

```powershell
Copy-Item .env.example .env
Copy-Item frontend/.env.example frontend/.env
```

macOS 或 Linux：

```bash
cp .env.example .env
cp frontend/.env.example frontend/.env
```

打开 `.env`，至少替换以下值：

- `SECRET_KEY`：给本地会话签名使用的随机长字符串；
- `FIRST_SUPERUSER`：首次启动时创建的管理员邮箱；
- `FIRST_SUPERUSER_PASSWORD`：仅在本地使用的管理员密码；
- `POSTGRES_PASSWORD`：本地数据库密码；
- `DATABASE_URL`：其中数据库密码必须与 `POSTGRES_PASSWORD` 一致。

如果密码含有 `@`、`:`、`/`、`#` 等字符，需要在数据库 URL 中进行 URL 编码。第一次体验可以使用不含特殊符号的本地密码；不要把 `.env.example` 中的 `changethis` 用于任何公开环境。

默认前端开发配置为：

```text
VITE_API_URL=http://localhost:8000
MAILPIT_HOST=http://localhost:8025
```

## 4. 方式 A：使用 Docker Compose

这是第一次运行时较简单的路径。镜像会构建前端，并由 FastAPI 提供页面和 API。

```bash
docker compose build
docker compose run --rm backend bash scripts/prestart.sh
docker compose up -d --wait backend mailpit
```

`prestart.sh` 会执行数据库迁移并创建初始管理员数据。等待命令结束后访问：

| 入口 | 默认地址 |
|---|---|
| 项目页面 | <http://localhost:8000> |
| API 文档 | <http://localhost:8000/docs> |
| 邮件测试页面 | <http://localhost:8025> |

使用 `.env` 中设置的 `FIRST_SUPERUSER` 和 `FIRST_SUPERUSER_PASSWORD` 登录。

停止服务：

```bash
docker compose down
```

`docker compose down` 默认保留数据库卷。只有在你确认不再需要本地数据时，才使用 `docker compose down -v` 删除数据库卷。

## 5. 方式 B：分别启动后端和前端

先启动开发数据库和本地邮件服务：

```bash
docker compose up -d db mailpit
```

第一个终端启动后端：

```bash
cd backend
uv sync
uv run alembic upgrade head
uv run python app/initial_data.py
uv run fastapi dev
```

第二个终端在项目根目录启动前端：

```bash
bun install
bun run dev
```

默认入口如下：

| 服务 | 默认地址 |
|---|---|
| 前端开发服务器 | <http://localhost:5173> |
| 后端 API | <http://localhost:8000> |
| API 文档 | <http://localhost:8000/docs> |
| Mailpit | <http://localhost:8025> |

前端通过 `frontend/.env` 中的 `VITE_API_URL` 访问后端。若端口已被其他程序占用，请修改启动命令和对应环境变量，并以终端输出为准。

## 6. 建议的首次操作

登录后依次检查：

1. 进入设备分类并创建至少一个分类；
2. 创建设备并确认默认状态为 `idle`；
3. 编辑设备并观察版本检查；
4. 执行一次合法的状态转换，非 `idle` 目标填写原因；
5. 软删除设备并在回收站查看；
6. 恢复设备；
7. 在 API 文档中确认接口和响应。

演示数据是合成数据，使用方式见 [演示数据说明](../demo-data/README.md)。当前没有自动导入脚本，需要先创建分类，再把返回的分类 ID 映射到演示记录的 `category_ids`。

## 7. 常见问题

### 页面能打开但 API 请求失败

确认后端运行在 `http://localhost:8000`，并检查 `frontend/.env` 的 `VITE_API_URL`。修改环境文件后需要重启 Vite。

### 数据库连接失败

确认 Docker 数据库已启动，检查 `.env` 中数据库密码与 `DATABASE_URL` 是否一致，并确认 URL 中的特殊字符已经编码。

### 首次登录失败

确认已经执行数据库迁移和 `python app/initial_data.py`，并使用 `.env` 中的完整管理员邮箱和密码。

### 为什么文档中的 15173 和 18000 不是默认地址

`15173` 和 `18000` 是隔离测试中特意选择的端口，用来避免与本机日常服务冲突。日常开发默认使用 Vite 的 `5173` 和 FastAPI 的 `8000`。

## 8. 停止和清理

本地开发时，在前后端终端分别按 `Ctrl+C`。需要停止数据库和 Mailpit 时运行：

```bash
docker compose down
```

在确认不再需要本地数据库数据前，不要添加 `-v` 参数。
