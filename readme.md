# FastAPI 后端开发模板

一个面向业务开发的 FastAPI 后端模板项目。项目灵感来源于 **Django 的 Admin/Model 思路** 和 **Java SpringBoot 的分层组织方式**，目标是在 FastAPI 生态下提供一套清晰、可扩展、开箱即用的后端基础架构。

模板内置用户模块、认证鉴权、统一响应、异常处理、请求日志、后台管理、配置管理、MySQL、Redis、邮件、WebSocket、生产启动脚本等常用能力，适合作为中小型业务系统、管理后台、API 服务的基础工程。

> 配套Apifox接口文档：https://s.apifox.cn/f831c5ef-d359-4641-a8b8-56248768ffe9

## 项目预览

### 后台首页

![后台首页](./docs/index.png)

### 用户管理

![用户管理](./docs/useradmin.png)

### 请求日志管理

![请求日志管理](./docs/requestadmin.png)

## 核心特性

- **分层架构**：按 `Controller`、`Logic`、`Model` 拆分业务，接近 SpringBoot 常见的控制器、服务、模型分层。
- **模块化服务目录**：每个业务模块独立放在 `application/service/<module>/` 下，便于扩展和维护。
- **自动注册机制**：路由、异常、中间件、后台管理按目录约定自动加载，减少重复配置。
- **后台管理**：基于 `fastadmin` 集成后台管理能力，并封装 `BaseAdmin`，支持读取 ORM 字段 `description` 作为后台列名。
- **认证鉴权**：基于 JWT、Redis、依赖注入实现登录态校验和当前用户获取；密码使用 bcrypt 加盐哈希，登录失败带限流保护，支持 `Bearer` Token 与退出登录。
- **统一响应和状态码**：通过 `ResponseUtil` 和 `StatusCodeEnum` 规范接口返回结构。
- **日志脱敏**：请求日志自动跳过登录/注册等敏感路径，并对密码、Token、验证码等字段脱敏。
- **统一异常处理**：自定义 `BasicException` 和全局异常处理器，集中处理业务异常和系统异常。
- **请求日志**：中间件在响应完成后直接异步写入系统日志表，不进入 ReArq 任务队列。
- **异步 ORM**：使用 `tortoise-orm` 连接 MySQL，支持模型化开发和可选自动建表。
- **Redis 工具封装**：封装缓存、验证码、Token、WebSocket 消息等常见操作。
- **后台任务**：基于 ReArq 和 Redis，将耗时或可重试任务与 Web 进程隔离；任务管理界面挂载在 `/rearq`。
- **进程管理**：通过 `manage.sh` 分别管理 Web 服务与 ReArq worker。

## 技术栈

| 类型 | 技术 |
| --- | --- |
| Web 框架 | FastAPI |
| ASGI 服务 | Uvicorn / uvloop |
| ORM | tortoise-orm |
| 数据库 | MySQL + asyncmy |
| 缓存 | Redis |
| 后台任务 | ReArq |
| 认证 | pyjwt |
| 后台管理 | fastadmin |
| 配置 | `.env` / python-dotenv |
| 日志 | loguru |
| 邮件 | zmail |
| 序列化 | orjson |
| WebSocket | Starlette WebSocket |
| 接口测试 | FastAPI TestClient / httpx2 |

依赖在 [pyproject.toml](./pyproject.toml) 中声明，并由 [uv.lock](./uv.lock) 锁定。

## 环境要求

- Python `>= 3.12`
- MySQL
- Redis
- `uv` 包管理器

## 快速开始

### 1. 安装依赖并创建本地配置

```bash
./manage.sh init
./manage.sh sync
```

`./manage.sh init` 只会在 `.env` 不存在时创建它，不会覆盖已有配置。编辑根目录 `.env`，填写 MySQL 数据库名、用户名和密码、`SECRET_KEY`、初始管理员密码。Redis 默认连接本机；邮箱配置 `EMAIL_FROM` 和 `EMAIL_PASSWORD` 可同时留空。

完整配置项及逐项说明见 [.env.example](./.env.example)。

`SECRET_KEY` 可使用 `python3 -c 'import secrets; print(secrets.token_urlsafe(32))'` 生成。`.env` 已加入 Git 忽略规则，不要把它提交或打进发布包。

依赖源由 `.env` 中的 `UV_DEFAULT_INDEX` 指定。修改依赖源后运行 `./manage.sh lock` 更新锁文件，再运行 `./manage.sh sync`；日常安装使用已锁定的依赖。

应用启动时从项目根目录 `.env` 加载配置；缺少文件或必填项时会明确报错。

ReArq 使用 MySQL 保存任务和执行结果（`rearq_job`、`rearq_job_results`）。设置
`auto_create_table: true` 时应用启动会建表；生产环境关闭自动建表时，请先通过数据库部署流程创建这两张表。

Web 与 worker 从同一个 `.env` 读取配置，密钥和数据库连接保持一致。相对 `LOG_DIR` 路径以项目根目录为基准。

### 2. 启动项目

开发模式：

```bash
./manage.sh web start dev
```

生产模式：

```bash
./manage.sh worker start
./manage.sh web start pro
```

访问地址：

```text
http://127.0.0.1:7878
```

后台管理：

```text
http://127.0.0.1:7878/admin
```

任务管理：

```text
http://127.0.0.1:7878/rearq
```

初始超级管理员账号由 `.env` 的 `SUPER_ADMIN_USERNAME` 和 `SUPER_ADMIN_PASSWORD` 决定；首次启动且用户表为空时，系统会创建该用户。

## 接口测试

测试目录位于项目根目录：

```text
tests/
```

当前示例：

```text
tests/test_user.py
```

示例使用标准库 `unittest`，通过独立的 FastAPI 测试应用挂载用户路由，并模拟业务逻辑，验证接口参数和响应；无需连接 MySQL、Redis 或自动登录。需要验证完整应用、鉴权及中间件时，可另写集成测试并准备隔离的测试数据库与服务，避免使用生产配置。

从项目根目录运行全部测试：

```bash
./manage.sh run python -m unittest discover -s tests -p 'test_*.py' -v
```

在 PyCharm、VS Code 等 IDE 中直接运行测试文件时，需保证项目根目录在 Python 的模块搜索路径中。应用配置固定从项目根目录 `.env` 读取，不依赖运行时的工作目录。

## 生产启动脚本

项目通过 [manage.sh](./manage.sh) 管理 Web 服务和 ReArq worker。生产环境先启动 worker，再启动 Web：

```bash
./manage.sh worker start
./manage.sh web start pro
```

常用命令：

```bash
./manage.sh web start dev       # 启动开发 Web
./manage.sh web stop            # 优雅停止 Web
./manage.sh web kill            # 强制停止 Web
./manage.sh web restart pro     # 以生产模式重启 Web
./manage.sh web status          # 查看 Web 状态
./manage.sh web logs            # 查看 Web 输出
./manage.sh worker start        # 启动 worker
./manage.sh worker stop         # 停止 worker
./manage.sh worker status       # 查看 worker 状态
./manage.sh worker logs         # 查看 worker 输出
```

启动脚本使用 `uv sync --locked` 安装锁定依赖，再用 `uv run --locked` 启动进程。脚本会各自保存 Web/worker 的 PID 和运行输出；项目日志位于 `.env` 指定的 `LOG_DIR` 中，默认是项目根目录的 `logs/`。

可通过 `UV_BIN` 指定 uv 可执行文件；`UV_DEFAULT_INDEX`、`STOP_TIMEOUT` 和 `LOG_LINES` 可通过环境变量覆盖 `.env` 中的索引或脚本默认值。

```bash
UV_DEFAULT_INDEX=https://pypi.org/simple ./manage.sh web start pro
```

Web 标准输出保存在 `${LOG_DIR}/process.log`，ReArq 标准输出保存在
`${LOG_DIR}/rearq-process.log`。ReArq 的管理页面和 API 位于 `/rearq`，接口文档位于 `/rearq/docs`。

生产部署建议配合 Nginx、Caddy 或其他网关使用，负责 HTTPS、反向代理、静态资源缓存和访问控制。

## 项目结构

```text
fastapi-template/
├── application/
│   ├── __init__.py                 # FastAPI 应用创建、ORM/路由/中间件/异常/后台注册
│   ├── config/                     # 配置读取与配置对象
│   │   ├── DatabaseConfig.py       # MySQL / Redis 配置
│   │   ├── EmailConfig.py          # 邮件配置
│   │   ├── ServerConfig.py         # 服务、CORS、Token 等配置
│   │   ├── WorkerConfig.py         # ReArq 队列、重试和并发配置
│   │   └── __init__.py             # 读取并校验根目录 .env
│   ├── dependency/                 # 依赖注入
│   │   └── AuthDependency.py       # Token 解析、登录校验、当前用户
│   ├── exception/                  # 异常体系
│   │   ├── BasicException.py       # 业务异常
│   │   └── __init__.py             # 全局异常处理
│   ├── initial/                    # 基础类
│   │   ├── BaseAdmin.py            # 后台管理基类
│   │   ├── BaseController.py       # 根路由和 WebSocket 基础入口
│   │   ├── BaseEntity.py           # 通用实体
│   │   ├── BaseEnum.py             # 状态码等枚举
│   │   └── BaseModel.py            # ORM 模型基类
│   ├── middleware/                 # 中间件
│   │   ├── PermissionMiddleware.py # 用户权限处理
│   │   └── ProcessMiddleware.py    # 请求处理和请求日志采集
│   ├── service/                    # 业务模块
│   │   ├── common/                 # 通用服务，如验证码
│   │   ├── system/                 # 系统模块，如请求日志/响应日志后台管理
│   │   └── user/                   # 用户模块，含用户接口、模型、后台管理
│   ├── util/                       # 工具包
│   │   ├── CommonUtil.py
│   │   ├── EmailUtil.py
│   │   ├── FileUtil.py
│   │   ├── LogUtil.py
│   │   ├── MysqlUtil.py
│   │   ├── RedisUtil.py
│   │   ├── RequestLogUtil.py        # 直接持久化请求日志
│   │   ├── ResponseUtil.py
│   │   ├── StringUtil.py
│   │   ├── TimeUtil.py
│   │   ├── TokenUtil.py
│   │   └── WebSocketUtil.py
│   └── worker/                     # ReArq 生产端、任务函数与 worker 生命周期
│       ├── __init__.py
│       └── Worker.py
├── docs/                           # 项目截图
├── tests/                          # 独立测试目录
│   ├── __init__.py
│   └── test_user.py                 # 用户接口测试示例
├── manage.sh                       # uv 驱动的 Web / worker 进程及依赖管理
├── pyproject.toml                  # 项目依赖声明
├── uv.lock                         # 锁定依赖版本
├── .python-version                 # uv 使用的 Python 版本
├── .env                            # 本地配置，Git 忽略
├── .env.example                    # 带逐项注释的配置示例
├── main.py                         # Web / ReArq worker 启动入口
└── readme.md
```

## 架构约定

### Controller

负责定义路由、接收参数、调用业务逻辑、返回统一响应。

示例位置：

```text
application/service/user/Controller.py
```

### Logic

负责业务规则、数据校验、流程编排。控制器不直接写复杂业务逻辑。

示例位置：

```text
application/service/user/Logic.py
```

### Model

负责 ORM 模型定义。模型字段建议补充 `description`，后台管理会读取它作为展示名称。

示例：

```python
username = CharField(max_length=16, null=False, unique=True, description="用户名")
```

### Entity

负责 Pydantic 入参、出参模型定义。

### Admin

负责后台管理配置。模块下新增 `Admin.py` 后，会被自动注册。

示例：

```text
application/service/user/Admin.py
application/service/system/Admin.py
```

## 后台管理

后台管理基于 [`fastadmin`](https://vsdudakov.github.io/fastadmin/)，项目额外封装了 `BaseAdmin`，用于补齐模板常用能力：

- 自动根据模型 `Meta.table_description` 生成后台模块名称。
- 自动读取 ORM 字段的 `description` 作为表格列名和表单字段名。
- 保留真实主键字段，兼容 fastadmin 的修改、删除、行选择逻辑。
- 修改数据时自动过滤主键和只读字段，避免更新主键报错。
- 内置批量删除动作。
- 支持 widget action 图表统计，例如请求统计。

用户后台示例：

```python
@register(UserModel)
class UserAdmin(BaseAdmin):
    menu_section = "业务管理"
    list_display = ["id", "avatar", "username", "nickname", "intro", "is_disabled", "is_employee", "is_superuser"]
    list_filter = ["is_disabled", "is_employee", "is_superuser"]
    search_fields = ["username", "nickname"]
    ordering = ["-id"]
```

请求日志后台示例：

```python
@register(SystemRequestLogModel)
class SystemRequestLogAdmin(BaseAdmin):
    menu_section = "系统管理"
    list_display = ["id", "request_id", "request_ip", "request_path"]
    search_fields = ["request_ip", "request_path"]
    ordering = ["-id"]
```

## 自动注册规则

项目通过 `application/util/__init__.py` 中的注册函数自动加载约定文件。

新增业务模块时推荐结构：

```text
application/service/example/
├── Admin.py       # 可选，后台管理
├── Controller.py  # 可选，接口路由
├── Entity.py      # 可选，Pydantic 实体
├── Logic.py       # 可选，业务逻辑
├── Model.py       # 可选，ORM 模型
└── __init__.py
```

只要文件名符合约定：

- `Controller.py` 会自动注册路由
- `Admin.py` 会自动注册后台管理
- `application/middleware/*.py` 会自动注册中间件
- `application/exception/*.py` 会自动注册异常处理

## 接口响应格式

统一响应结构：

```json
{
  "code": 2000,
  "data": {},
  "message": "ok"
}
```

状态码集中定义在：

```text
application/initial/BaseEnum.py
```

业务异常示例：

```python
raise BasicException(status_code=StatusCodeEnum.USER_NOT_FOUND)
```

## 请求日志

`ProcessMiddleware` 会为请求生成 `x-request-id`，并异步写入请求日志表。为了降低性能开销，请求体采集做了限制：

- 只采集 `POST`、`PUT`、`PATCH`
- 只采集小体积文本请求体
- 大请求体标记为 `BODY_TOO_LARGE`
- 文件上传标记为 `FILE`
- 本地回环请求不记录

请求日志可在后台的“系统管理”中查看，并支持基础统计图表。

## 用户与认证

用户模块包含：

- 用户名、头像、昵称、密码和简介资料；后台可管理禁用、员工和超级管理员权限标记
- 用户名、密码注册与登录（注册时可选填头像和简介）
- Token 生成与校验
- 当前用户依赖
- 超级管理员识别
- 后台登录认证

登录成功后，业务接口可通过 `Authorization` 请求头携带 Token。

鉴权依赖位于：

```text
application/dependency/AuthDependency.py
```

## WebSocket

基础 WebSocket 入口位于：

```text
application/initial/BaseController.py
```

WebSocket 工具封装位于：

```text
application/util/WebSocketUtil.py
```

Redis 可用于跨进程消息同步，适合多 worker 场景下的通知推送。

## 常用命令

开发启动：

```bash
./manage.sh web start dev
```

生产启动：

```bash
./manage.sh web start pro
```

后台进程启动：

```bash
./manage.sh web start pro
```

查看后台进程：

```bash
./manage.sh web status
```

运行接口测试：

```bash
./manage.sh run python -m unittest discover -s tests -p 'test_*.py' -v
```

停止后台进程：

```bash
./manage.sh web stop
```

## 数据库迁移

项目通过根目录 `migrate.sh` 和 `migration/migrations/` 目录管理数据库表结构变更。迁移文件命名为 `<版本号>_<名称>.sql`，回滚脚本为同名 `.down.sql`；执行记录保存在 `schema_migration` 表。

```bash
./migrate.sh new add_order_table   # 创建新的迁移文件
./migrate.sh up                    # 执行所有待应用的迁移
./migrate.sh status                # 查看迁移状态
./migrate.sh down --steps 1        # 回滚最近的迁移（需要 .down.sql）
./migrate.sh baseline              # 将现有迁移标记为已应用，不执行 SQL
```

`up` 按版本号升序执行，可用 `--target <版本号>` 只执行到指定版本。已应用过的迁移文件被修改时会拒绝继续执行，需要先核对数据库。MySQL 中的 DDL 会隐式提交事务，无法整体回滚，重要变更前请先备份数据。

迁移脚本由各产品项目通过 `./migrate.sh new <name>` 自行创建，位于 `migration/migrations/`，该目录已在 `.gitignore` 中排除，不随模板提交。已有数据库可执行 `./migrate.sh baseline` 将当前迁移标记为已应用。ReArq 任务记录表仍由 `MYSQL_AUTO_CREATE_TABLE` 控制，首次部署请提前建表或开启自动建表。

迁移目录默认是 `migration/migrations/`，可通过 `.env` 或环境变量 `MIGRATION_DIR` 覆盖。

## 开发建议

- 新业务优先按 `service/<module>/Controller.py`、`Logic.py`、`Model.py` 组织。
- 控制器只处理 HTTP 层逻辑，复杂业务放在 `Logic`。
- ORM 字段建议补充 `description`，便于后台管理自动生成中文列名。
- 配置项统一放入项目根目录 `.env`，不要在业务代码中硬编码。
- 业务错误优先使用 `BasicException` 和 `StatusCodeEnum`。
- 涉及用户态的接口优先复用 `AuthDependency.py` 中的依赖。
- 新增接口测试放在根目录 `tests/` 下，IDE 运行时将工作目录设置为项目根目录。
- 生产环境建议关闭 `auto_create_table`，统一使用 `./migrate.sh` 管理表结构。

## 注意事项

- `.env` 包含数据库、Redis、密钥、邮箱等配置，已加入 Git 忽略规则，不应提交到仓库。
- `fastadmin` 是第三方后台库，项目通过 `BaseAdmin` 做了适配封装，尽量避免直接修改三方库源码。
- 多 worker 模式下，依赖内存状态的逻辑需要谨慎，建议通过 Redis 或数据库共享状态。
- 如果部署在反向代理后面，请正确传递 `X-Forwarded-For`，请求日志会优先读取该字段作为客户端 IP。

## 开源协议

本项目基于 [Apache License 2.0](./LICENSE) 开源。
