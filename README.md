# 科创项目申报辅助平台

本目录是《服务器部署手册》在**当前这台 Windows 电脑**上的完整落地结果：代码已构建、数据库已初始化、
前后端已启动并通过第 7 节全部验收项。同时提供一份可公网访问的 **GitHub Pages 静态演示版**。

| 入口 | 地址 |
| --- | --- |
| 本地平台首页（HTTP） | <http://127.0.0.1:8080> |
| 本地平台首页（HTTPS，自签名证书） | <https://127.0.0.1:8443> |
| 公网演示（GitHub Pages，静态演示版） | <https://visitor-citizen.github.io/Project-Application-Platform/> |
| 接口文档 Swagger（本地） | <http://127.0.0.1:8080/api/docs> |
| OpenAPI JSON（本地） | <http://127.0.0.1:8080/api/openapi.json> |

![门户首页](screenshots/portal.png)

## 登录账号

演示库已导入样例业务数据（14 个项目、7 份申报书、7 个订单、10 个账号）。

| 角色 | 账号 | 密码 | 进入的页面 |
| --- | --- | --- | --- |
| 平台管理员 | `admin` | 见 `app\backend\.env` 的 `DEMO_PASSWORD` | `/admin/dashboard` |
| 科研人员 | `researcher` | 见 `app\backend\.env` 的 `DEMO_PASSWORD` | `/researcher/home` |
| 咨询师 | `consultant` | 见 `app\backend\.env` 的 `DEMO_PASSWORD` | `/consultant/dashboard` |

> 演示密码在首次部署时随机生成，写入 `app\backend\.env` 的 `DEMO_PASSWORD`。正式库（`innovation_prod`）已单独创建管理员
> `admin`，密码写在 `runtime\state.json` 的 `prodAdminPassword`（本机随机生成）。
> 上述凭据只存在于本机，**不随代码发布**；上线服务器时必须全部更换。

## GitHub Pages 公网演示（静态演示版）

公网演示地址：<https://visitor-citizen.github.io/Project-Application-Platform/>
（GitHub Pages 已启用，Source 为 `gh-pages` 分支；更新与维护方式见 [分支管理规范.md](分支管理规范.md)）。

GitHub Pages 只能托管静态文件，因此公网演示版是**纯前端 + 浏览器内 Mock API**：

- 演示账号：`researcher` / `consultant` / `admin`，**任意密码**均可登录；
- 数据由后端 `fixtures.json` 生成，保存在浏览器 `localStorage`，页面顶部可“重置演示数据”；
- 覆盖门户、登录注册、科研工作台、申报书、智能问答、订单协同、管理后台等主要页面与操作；
- 构建：`cd app/frontend && npm run build:demo`；本地预览：`npm run preview:demo`
  （<http://127.0.0.1:4174/Project-Application-Platform/>）；
- 正常构建 `npm run build` 不启用 Mock，仍调用真实 `/api/`，本地完整版不受影响。

![GitHub Pages 演示版](screenshots/github-pages-demo.png)

## 日常使用

| 操作 | 双击 | 或命令行 |
| --- | --- | --- |
| 启动全部服务 | `启动网站.cmd` | `powershell -ExecutionPolicy Bypass -File scripts\12-start-all.ps1` |
| 停止全部服务 | `停止网站.cmd` | `powershell -ExecutionPolicy Bypass -File scripts\10-stop-all.ps1` |
| 查看运行状态 | `查看状态.cmd` | `powershell -ExecutionPolicy Bypass -File scripts\11-status.ps1` |
| 重新验收 | — | `powershell -ExecutionPolicy Bypass -File scripts\07-acceptance.ps1` |
| 从头重新部署 | — | `powershell -ExecutionPolicy Bypass -File scripts\deploy-all.ps1` |
| 切换演示库 / 正式库 | — | `... scripts\13-switch-database.ps1 -Target demo`（或 `prod`） |

服务是**后台进程 + PID 文件 + 日志**的托管方式（等价于服务器上的 systemd 单元）。

### 开机自启与看门狗（已启用）

- 登录 Windows 后自动启动平台（“启动”文件夹里的 `科创项目申报辅助平台.lnk`，约 15 秒）。
- 常驻看门狗每 2 分钟巡检 PostgreSQL / Redis / API / Nginx，发现停止会自动拉起，
  自愈记录写入 `runtime\logs\watchdog.log`。
- 主动执行 `停止网站.cmd` 时看门狗会暂停，不会和你抢；再次启动后恢复守护。
- 取消自启：`scripts\16-remove-autostart.ps1`；重新启用：`scripts\14-setup-autostart.ps1`。

> 若还是打不开页面：先双击 `启动网站.cmd`（补齐所有服务并打开浏览器），仍不行就看
> `runtime\logs` 下对应进程的 `.err.log`。

## 目录结构

```
科创项目申报辅助平台\
├─ README.md                  ← 本文件：总览与日常运维
├─ 本机部署手册.md             ← 逐节对照《服务器部署手册》的本机实现与偏差说明
├─ 分支管理规范.md             ← main/develop/feature/release/hotfix 与 GitHub Pages 发布流程
├─ 验收报告.md                 ← 第 7 节验收的自动生成结果（18/18）
├─ 启动网站.cmd / 停止网站.cmd / 查看状态.cmd
├─ app\                       ← 源码副本
│  ├─ backend\                ← FastAPI：.venv、.env、app\、local_runtime\
│  ├─ frontend\               ← Vue 3 + Vite：node_modules、dist\
│  │  ├─ src\demo\            ← GitHub Pages 演示：Mock API（mock.js）与演示数据（data.json）
│  │  ├─ scripts\             ← 演示数据生成、404.html/.nojekyll 后处理
│  │  └─ .env.demo            ← 演示构建参数（VITE_DEMO、VITE_BASE）
│  ├─ README.md / 业务说明.md / 服务器部署手册.md / .gitignore
├─ .github\                   ← PR 模板（后续可放 Actions 工作流）
├─ docs\ci\                   ← 可选的 GitHub Actions 发布示例
├─ config\
│  └─ nginx.conf.template     ← 前端入口模板（静态 + /api 反代 + SPA 回退）
├─ scripts\
│  ├─ 01-install-deps.ps1     ← 手册 §1 环境与构建
│  ├─ 02-setup-runtime.ps1    ← 手册 §2 数据库 / 会话存储 / 事件通道
│  ├─ 03-configure-env.ps1    ← 手册 §3 .env 与连通性检查
│  ├─ 04-init-data.ps1        ← 手册 §4 建表与账号初始化
│  ├─ 05-start-services.ps1   ← 手册 §5 worker + API
│  ├─ 06-setup-web.ps1        ← 手册 §6 Nginx 入口（可选 HTTPS）
│  ├─ 07-acceptance.ps1       ← 手册 §7 验收并生成报告
│  ├─ 10-stop-all.ps1 / 11-status.ps1 / 12-start-all.ps1
│  ├─ 13-switch-database.ps1  ← 演示库 / 正式库切换
│  ├─ 14-setup-autostart.ps1  ← 登录自启与看门狗配置
│  ├─ 15-watchdog.ps1 / 15-watchdog-loop.ps1 ← 看门狗检查与常驻循环
│  ├─ 16-remove-autostart.ps1 ← 取消自启
│  ├─ deploy-all.ps1          ← 一键按 1→7 顺序部署
│  ├─ gen_cert.py             ← 本机自签名证书
│  └─ lib\common.ps1          ← 目录、端口、进程托管、盘符映射等公共函数
├─ runtime\                   ← 运行期数据（不纳入源码）
│  ├─ pgsql-data\             ← 平台独立的 PostgreSQL 18 数据目录（127.0.0.1:5433）
│  ├─ nginx\                  ← Nginx for Windows 1.27.4 及站点配置
│  ├─ certs\                  ← 自签名证书（local.crt / local.key）
│  ├─ logs\                   ← 各服务日志、验收 JSON
│  ├─ run\                    ← 进程 PID 记录
│  ├─ state.json              ← 端口、账号、密码、HTTPS 开关等部署状态
│  └─ downloads\              ← 运行时安装包缓存
└─ screenshots\               ← 门户与登录页截图
```

## 服务与端口

| 服务 | 端口 | 监听 | 说明 |
| --- | --- | --- | --- |
| PostgreSQL 18 | 5433 | 127.0.0.1 | 平台独立实例，数据在 `runtime\pgsql-data`（不影响本机已有的 `D:\PostgreSQL\18` 服务） |
| Redis 协议服务 | 6379 | 127.0.0.1 | `local_runtime.session_store`（fakeredis 的 RESP 服务端），逻辑库 2、键前缀 `innovation:` |
| 事件转发 worker | — | — | `local_runtime.relay`：outbox → `event_activity`，替代 RabbitMQ 传输层 |
| FastAPI | 8103 | 127.0.0.1 | 由 Nginx 反向代理，不直接对外 |
| Nginx | 8080 / 8443 | 0.0.0.0 | 前端静态文件 + `/api/` 同源反代 + SPA 深链接回退 |

## 与《服务器部署手册》的对应关系

| 手册章节 | 本机实现 | 结果 |
| --- | --- | --- |
| §1 准备环境并构建源码 | Python 3.12.3 venv + `pip install -r requirements.txt`；`npm ci` + `npm run build` | `pip check` 通过，`dist\index.html` + `assets\` 已生成 |
| §2 数据库 / 会话 / 队列 | 用本机 PostgreSQL 18 二进制新建独立实例；Redis 用 fake Redis 协议服务；消息队列改由进程内 relay 承担 | 库 `innovation`、`innovation_prod` 就绪，账号 `jp_innovation`，`PING True` |
| §3 环境配置与连通性 | 生成 `backend\.env`；实测三条链路 | `PostgreSQL ('innovation','jp_innovation')`、`Redis PING True`、事件转发 `True` |
| §4 初始化库与账号 | `init-db` + 表核对 + `seed-demo`；正式库 `init-db` + 建管理员 | 两库均为 **25 张应用表** |
| §5 托管 worker 与 API | 两个后台进程 + PID/日志托管，API 仅监听 127.0.0.1:8103 | `/api/health` 返回 `{"status":"ok",...}` |
| §6 域名 / HTTPS / 前端入口 | Nginx 1.27.4：8080 静态 + 反代；可选 8443 自签名 HTTPS | 深链接 `200 text/html`，`/api/health` 经入口返回 ok |
| §7 从外到内验收 | `scripts\07-acceptance.ps1` 自动执行 18 项检查 | **18/18 通过**，见 `验收报告.md` |

## 本机与服务器的 6 处差异

1. **PostgreSQL 独立实例**：本机 5432 已有 `postgresql-x64-18` 服务且密码未知，为避免改动现有数据库，
   本部署用同一套 PostgreSQL 18 二进制在 `runtime\pgsql-data` 初始化了独立实例（端口 5433，仅回环，
   本地认证为 trust）。服务器上仍按手册使用托管/同机 PostgreSQL 与密码认证。
2. **Redis 用 fakeredis**：本机没有 Redis 服务，且 Windows 官方无 Redis 发行版。`local_runtime.session_store`
   用 fakeredis 提供真实的 RESP 协议服务（Redis 7 命令集，支持 TTL、GETDEL、事务管道），因此会话、
   验证码限流行为与线上一致；数据在内存中（重启后需重新登录）。
3. **RabbitMQ 用事件转发替代**：Windows 装 RabbitMQ 需 Erlang 与管理员权限，本机改由
   `local_runtime.relay` 在数据库事务内完成 outbox 的“发布确认”与幂等“消费落库”，保留
   `event_outbox` → `event_activity` 的完整语义。`.env` 中 `RABBITMQ_URL` 仍保留，服务器上直接换回
   `app.worker` 即可。
4. **HTTPS 为自签名证书**：`https://127.0.0.1:8443` 可用，但浏览器会提示证书不受信任；
   公网部署时按手册换成 Let's Encrypt 等真实证书并设置 `COOKIE_SECURE=true`。
5. **Nginx 中文路径**：Windows 版 nginx 使用 ANSI API，无法打开含“科创项目申报辅助平台”字样的目录。
   启动时用 `subst` 把项目根映射为盘符（当前为 `Z:`），nginx 的 prefix 与相对路径全部落在 ASCII 路径上，
   配置中 `/api/` 反代、`/assets/` 404、深链接回退规则与手册完全一致。
6. **应用源码零改动**：`app\` 是源码原样副本，本机新增的只有 `app\backend\local_runtime\`（4 个运行层
   模块）与 `scripts\`、`config\`。回到服务器部署时直接按原手册操作即可。

## 常用运维

```powershell
# 看接口与业务表
curl.exe -s http://127.0.0.1:8080/api/health
curl.exe -s http://127.0.0.1:8080/api/portal

# 看日志（哪个进程有问题看哪个）
Get-Content runtime\logs\api.err.log -Tail 50
Get-Content runtime\logs\worker.err.log -Tail 50
Get-Content runtime\logs\redis.err.log -Tail 50
Get-Content runtime\nginx\logs\nginx-error.log -Tail 50
Get-Content runtime\logs\postgres.log -Tail 50

# 备份业务库（演示库）
& "D:\PostgreSQL\18\bin\pg_dump.exe" -h 127.0.0.1 -p 5433 -U jp_innovation -d innovation -f "backup_innovation.sql"
```

### 常见问题

| 现象 | 处理 |
| --- | --- |
| 浏览器打不开 8080 | 先跑 `查看状态.cmd`；若 Nginx 停止，执行 `启动网站.cmd` 重新拉起 |
| 页面 403 / 刷新 404 | 确认 `app\frontend\dist\index.html` 存在；重新执行 `scripts\06-setup-web.ps1` |
| 接口 502 | API 未启动或崩溃：看 `runtime\logs\api.err.log`，再执行 `scripts\05-start-services.ps1` |
| 登录成功但一直跳回登录页 | 检查是否用 `https://127.0.0.1:8443` 访问而证书未被信任，或 `.env` 的 `COOKIE_SECURE` 与实际协议不一致 |
| 登录后事件列表不动 | 确认 `runtime\logs\worker.err.log` 无异常；事件由 `local_runtime.relay` 写入 |
| 端口被占用 | 本平台固定 5433/6379/8103/8080/8443；改端口后需同步改 `scripts\lib\common.ps1` 与 `config\nginx.conf.template`，再跑 02/03/06 |
| 忘记演示密码 | 看 `app\backend\.env` 的 `DEMO_PASSWORD`；正式库管理员密码看 `runtime\state.json` |

## 回到服务器部署

服务器上**不需要**本目录的 `scripts\`、`runtime\`、`local_runtime\`。把 `app\backend`、`app\frontend` 按
《服务器部署手册》部署，使用真实 PostgreSQL、Redis、RabbitMQ 与证书即可。本机新增文件不修改任何原有
源码，因此可以作为同一份代码的两套部署形态长期维护。

> 详细的分步记录、实际命令输出与偏差说明见 [本机部署手册.md](本机部署手册.md)。

## 发布到 GitHub 与版本管理

- 仓库：<https://github.com/Visitor-citizen/Project-Application-Platform>（公开）
- 根目录 `.gitignore` 已排除 `runtime\`、`app\backend\.env`、`.venv`、`node_modules`、`dist`、日志、证书与数据库等本机内容。
- 分支模型与发布流程见 [分支管理规范.md](分支管理规范.md)：`main` 稳定发布、`develop` 集成、`feature/*` 开发、
  `release/*` 发布准备、`hotfix/*` 紧急修复、`gh-pages` 静态演示站。
- 更新后推送：`git add -A` → `git commit -m "更新说明"` → `git push`。
- 公网演示更新：重新执行 `cd app/frontend && npm run build:demo`，把 `dist\` 内容提交到 `gh-pages` 分支。
