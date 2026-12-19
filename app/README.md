# 科创项目申报辅助平台

这是从原「科创项目申报辅助平台」压缩包迁移的独立项目，角色包括科研人员、咨询师、平台管理员。具体页面、业务流程与外部接口见同目录的 [业务说明](业务说明.md)。

| 目录 | 内容 |
| --- | --- |
| `frontend/` | Vue 3、Vue Router、Tailwind CSS 和 Vite，包含 npm 锁文件 |
| `backend/app/domain/` | 本平台的 FastAPI 路由、关系模型、业务规则、演示数据 |
| `backend/app/core.py`、`auth.py` | PostgreSQL 事务、Redis 会话、角色权限及登录注册 |
| `backend/app/worker.py` | RabbitMQ 事件发布、消费与异步活动记录 |
| `backend/tests/` | 可在进程内运行的自动检查 |

## 目标环境接入

使用 Python 3.12 和 Node.js 22.12 或更高的兼容版本。复制 `backend/.env.example` 为 `backend/.env`，填入目标环境的 PostgreSQL、Redis（6.2 及以上）及 RabbitMQ 地址和凭据。为此项目分配独立数据库。Redis 键、会话 Cookie 与 RabbitMQ 队列名称已按项目区分。

在目标环境的 Python 虚拟环境内，进入 `backend/` 安装依赖并初始化数据库。

```sh
python -m pip install -r requirements.txt
python -m app.manage init-db
```

正式使用时以 `python -m app.manage create-admin` 创建首个管理员。需要原包演示场景时，在独立空库设置 `DEMO_PASSWORD` 后使用 `python -m app.manage seed-demo`。常用演示账号为 researcher、consultant、admin。API 启动及模块导入均不会自动写入样例数据。`init-db` 为当前模型创建新表。原压缩包包含源码和演示数据，已有 MySQL 业务库须另行映射导入。

API 进程入口为 `uvicorn app.main:app`，队列进程入口为 `python -m app.worker`。业务写入和待发送事件使用同一个数据库事务。worker 收到 RabbitMQ 发布确认后更新发送时间，消费端按事件 ID 去重并在数据库提交后确认消息。队列恢复后可继续处理积压事件。管理员可从 `GET /api/system/activity` 查看异步处理完成的记录。

前端在 `frontend/` 执行 `npm ci && npm run build` 生成 `dist/`。目标环境按同源方式提供静态文件，将 `/api/` 转发至 FastAPI，其他前端路由回退到 `dist/index.html`。默认使用 HTTPS 安全 Cookie，反向代理需保留原始 Host。接口说明在 `/api/docs`，OpenAPI JSON 在 `/api/openapi.json`。

## 隔离验证

在 `backend/` 执行以下命令。默认测试使用进程内 HTTP 客户端、内存数据库和测试替身，无须启动 Web 服务或中间件。

```sh
python -m pip install -r requirements-test.txt
python -m pytest -q
```

短信与 Kimi 登录按环境配置开启。演示验证码可在隔离环境中显式启用，正式短信投递需要接入短信网关。演示数据使用的账号密码在导入时设置。
