---
name: project-development
description: 基于 fastapi-template 开发新系统、新业务模块或修改现有后端功能时使用。先核实项目现行代码与规范，再按最接近的真实模块范例实现，遵守分层、自动发现、鉴权、统一响应、配置、测试与中文注释约定；避免照搬过时或不安全的示例实现。
---

# 基于本项目开发

本 Skill 用于在 `fastapi-template` 上持续开发业务系统。目标是让新功能看起来、运行起来都属于这个仓库，同时只复用已经验证过的约定，不把示例中的偶然写法或历史问题扩散到新代码。

## 开始前：确认当前事实

1. 阅读仓库根目录 `AGENTS.md`、`readme.md` 和本 Skill。
2. 检查工作区改动，保留用户已有修改。先确认目标模块、相邻模块、基础类和对应测试，再决定要动哪些文件。
3. 以当前运行时代码、当前配置和用户明确要求作为行为依据。README 用于理解当前产品结构；旧测试或旧文档与运行时代码冲突时，先识别冲突并按当前行为处理，不为通过过时断言恢复旧行为。
4. 先列清需求涉及的接口、数据、权限、后台、任务和配置，再选最接近的项目范例。仅创建实际需要的层和文件，不为形式凑齐 `Controller.py`、`Logic.py`、`Entity.py`、`Model.py`、`Admin.py`。
5. 不默认重构全局架构、替换技术栈或添加依赖。确有必要时，说明具体原因和影响范围。

## 范例如何选

| 需要实现的部分 | 优先参考 | 复用时注意 |
| --- | --- | --- |
| 完整业务纵向切片 | `application/service/user/` | 学习路由到业务逻辑、实体、模型、鉴权和后台的连接方式；不要复制其 SHA1/MD5 密码实现。 |
| 简单接口和业务编排 | `application/service/common/Controller.py`、`Logic.py` | Controller 保持薄，规则放 Logic；依赖外部服务的路径须针对新需求设计。 |
| 业务模型和后台管理 | `application/service/system/Model.py`、`Admin.py` | 参考多模型、关联关系、字段描述和后台只读/展示写法；后台动作必须匹配新业务权限。 |
| 统一响应、异常、认证 | `application/util/ResponseUtil.py`、`application/exception/BasicException.py`、`application/dependency/AuthDependency.py` | 通过项目已有封装保持 API 契约，不在业务代码里拼装另一套错误结构。 |
| 单元/API 测试 | `tests/test_user.py`、`tests/test_common.py`、`tests/test_http_middleware.py` | 用小型 FastAPI 应用、依赖覆盖和 mock 隔离数据库、Redis、邮件等外部服务。 |
| 异步通知与队列 | `application/util/WebSocketUtil.py`、`application/worker/` | 先确认消息语义、任务注册和生命周期；不能把所有后台工作都塞入队列。 |

示例是结构参考，不代表每一行都正确或适合复制。特别是 `user/Util.py` 的哈希方案、`user/Admin.py` 的模拟文件上传地址和固定外链都是旧示例，不能用于新功能。鉴权、凭据、文件上传、支付和数据隔离要按新需求采用安全实现。

## 项目结构与自动发现

业务模块放在 `application/service/<小写模块名>/`，保留 `__init__.py`。模块内部按实际需要使用项目约定的 PascalCase 文件名：

- `Controller.py`：HTTP 路由和参数/依赖接线。
- `Logic.py`：业务规则、校验、流程编排和数据访问调用。
- `Entity.py`：Pydantic 输入、输出和查询实体。
- `Model.py`：Tortoise ORM 模型。
- `Admin.py`：需要 fastadmin 后台管理时使用。
- `Enum.py`、`Util.py`：仅放模块专属且确有复用价值的枚举或小工具。

不要只凭文件名认为已完成注册。启动时的自动发现规则是：

- `application/util/__init__.py::register_routers` 扫描 `application/service/` 的直接子目录，导入 `Controller.py`，并挂载模块级 `router`。
- `register_admin` 扫描并导入 `Admin.py`；后台类需按 fastadmin 约定注册。
- `application/config/DatabaseConfig.py::scan_models` 通过 `Model.py` 收集 ORM 模型。
- 中间件和异常处理器分别由 `register_middleware`、`register_exceptions` 按各自目录约定发现。

新路由需使用明确、不冲突的模块前缀和 `summary`。除非自动发现机制确实不适用，不要重复修改总应用入口或手工维护模型列表。新增模块后，核对模块可导入、路由可发现、模型进入 Tortoise 配置、后台注册无冲突。

## 各层的项目约定

### Controller

- 声明模块级 `router: APIRouter`，设置稳定的 `prefix` 和中文 `tags`。
- 只做 HTTP 参数解析、依赖注入、调用 Logic 和统一响应，不放 ORM 查询或复杂业务规则。
- 使用 `async def`，调用异步业务函数时 `await`。
- 输入优先定义为 `Entity.py` 中的 Pydantic 模型；路径、查询参数和请求体的职责清楚。
- 返回 `ResponseUtil(data=...).success()` 或 `ResponseUtil().success()`。该封装返回 `JSONResponse`；添加 `response_model` 前核对实际序列化形状，不能把统一响应包误声明成业务实体。

### Logic

- 业务规则和数据读写放在 Logic；使用异步 Tortoise/Redis API，避免同步 I/O 阻塞事件循环。
- 业务失败抛 `BasicException(status_code=StatusCodeEnum.X)`。需要新业务码时在 `application/initial/BaseEnum.py` 增加并保持数值、描述唯一且清楚；不要用普通异常承载预期业务错误。
- 先校验权限、存在性、状态和输入边界，再执行写入；考虑重复请求、并发更新、部分失败和事务边界。
- 同步第三方库调用需像 `common/Logic.py` 的 SMTP 路径一样评估阻塞影响；有阻塞风险时使用线程池或改用异步客户端。
- 不返回或记录密码、Token、密钥等敏感字段。将模型转换为响应实体时显式筛选字段，避免直接暴露 `to_dict()` 的全部内容。

### Entity

- 输入实体继承 `BaseInputEntity`，其 `extra="forbid"` 会拒绝未声明字段；用 Pydantic v2 的 `Field` 声明范围、长度、默认值和中文 `description`。
- 输出实体按需继承 `BaseOutEntity`，该基类包含严格整数 `id` 和创建/更新时间字段；分页使用 `PagingEntity`，查询参数优先检查 `BaseQueryEntity`。
- 区分必填、可选和可空；不要为了省事把所有字段都设为 `Optional`。输出实体只包含 API 契约允许公开的数据。
- 若从 ORM 字典构造实体，确认字典字段与实体字段对应；不要把数据库内部字段、关系对象或密钥一并返回。

### Model 与数据库

- ORM 模型继承 `TortoiseBaseModel`，不要重复声明基类已有的 `id`、`create_datetime`、`update_datetime`。
- 给字段写清楚类型、空值、默认值、唯一约束、长度及 `description`；设置明确的 `Meta.table`、`Meta.table_description`，只为真实查询路径添加索引。
- 关系字段参照 `application/service/system/Model.py`，明确反向关系、删除策略和空值语义；避免无需求地引入循环依赖。
- 表结构变更不是仅改 Model。检查部署如何建表和保留现有数据；`MYSQL_AUTO_CREATE_TABLE` 是 schema 创建选项，不是数据库迁移方案。生产数据变更要给出可执行、可审阅的迁移安排。
- 当前项目没有自动迁移层时，不要声称 ORM 会安全地更新已有表结构。

### Admin

- 只在需求需要运营后台时新增 `Admin.py`。管理类继承 `BaseAdmin` 并注册对应模型，字段展示名优先依赖 ORM 字段 `description`。
- 明确 `list_display`、筛选、搜索、排序、只读字段、表单字段和动作；不允许普通后台操作修改密码哈希、系统审计记录或不可变字段。
- 对敏感模型覆写相应权限方法，检查新增、编辑、删除和批量动作是否符合业务授权。不要默认启用批量删除或暴露敏感字段。
- 项目 `system/Admin.py` 的统计图和关联字段可作扩展点范例，不要求每个管理页都加图表。

### 鉴权、配置与后台任务

- 登录态接口按语义使用 `Depends(verify_token)` 或 `Depends(get_current_user)`，并核对 `PermissionMiddleware` 对公开、匿名和禁用用户的处理。不能因为存在中间件就省略端点授权。
- 应用配置放在根目录 `.env`，示例写入 `.env.example` 且为配置项添加中文注释；`.env` 不提交。读取方式沿用 `application/config/` 的 typed helper，不硬编码环境差异和秘密。
- 依赖通过 `pyproject.toml` 管理，锁文件为 `uv.lock`。增加或移除依赖时同步更新锁文件，并按项目 `manage.sh` 提供的 `lock`、`sync`、`run` 命令执行获准的工作。
- ReArq 只用于确实需要独立执行、重试或延迟处理的任务。沿用 `application/worker/` 的任务注册和生命周期；提交任务用现有封装，处理超时、幂等和失败记录。请求日志已有直接持久化链路，不要改成队列任务。
- Redis 访问优先扩展 `RedisUtil`，避免业务模块各自创建客户端或拼接不一致的 Key。跨模块能力只有在确实共享时才放到 `application/util/`。

## 命名、注释和文档

- 包名小写；约定层文件、类、实体和 ORM 模型使用 PascalCase；函数和变量使用 `snake_case`。
- 新增公开函数、业务类和非显然分支时补简短中文 docstring/注释。接口写清楚 `summary`；注释解释规则和原因，不逐行复述代码。
- 注释、README、示例配置和实际行为同步维护。`readme.md` 面向项目使用者，只写当前功能、结构和用法，不写迁移过程或本次变更记录。
- 不为遵循格式引入无效抽象、空层、重复 DTO 或重复工具函数。

## 测试与交付检查

- 新行为的测试按需求授权和仓库现有风格安排。路由测试可只挂载目标 router，使用 `TestClient`、`dependency_overrides`；异步业务使用 `IsolatedAsyncioTestCase` 和 `AsyncMock` 隔离 ORM、Redis、邮件及队列。
- 覆盖成功路径、输入校验、权限拒绝和关键失败/边界行为；不要依赖真实生产数据库、Redis、邮件服务或外网完成单元测试。
- `tests/test_startup.py` 仍包含旧 YAML/`APP_CONFIG` 断言。若任务涉及启动或配置，先把这些断言与当前 `.env` 契约核对，不得按过期测试恢复 YAML 加载。
- 最后核对路由和模型自动发现、鉴权、响应格式、数据库变更、敏感字段、配置样例、测试范围和 `git diff`。只报告实际执行过的检查；不要把静态检查描述为运行时验收。

## 完成前核对

- [ ] 实现落在合适的模块与层，复用了最接近的当前范例。
- [ ] 自动注册路径、路由前缀、模型发现及后台权限已核对。
- [ ] 输入/输出、统一响应、业务错误、鉴权和敏感字段已核对。
- [ ] 数据库变更、配置、依赖和异步任务有对应的部署处理。
- [ ] 中文注释、使用者文档和获准的检查已完成；遗留问题和未验证项如实说明。
