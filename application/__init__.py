import logging
import os
from inspect import signature
from typing import Any

from fastapi import FastAPI
from jinja2 import pass_context
from starlette.requests import Request
from application.initial import lifespan
from application.config import PROJECT_NAME
from fastadmin import fastapi_app as admin_app
from fastapi.middleware.cors import CORSMiddleware
from application.util.TimeUtil import now_format_date
from application.initial.BaseController import router
from application.exception import low_exception_handler
from application.config.ServerConfig import ServerConfig, CORSConfig
from application.middleware.ProcessMiddleware import ProcessMiddleware
from application.util import register_routers, register_exceptions, register_middleware, register_admin
from application.worker import rearq
from rearq.server import templates as rearq_templates
from rearq.server.app import app as rearq_app

# ReArq 0.2.9 uses Starlette's pre-0.29 template call signature.
_rearq_template_response = rearq_templates.TemplateResponse
if "request" in signature(_rearq_template_response).parameters:
    def _template_response_compat(
        name: str,
        context: dict[str, Any],
        *args: Any,
        **kwargs: Any,
    ) -> Any:
        return _rearq_template_response(
            request=context["request"],
            name=name,
            context=context,
            *args,
            **kwargs,
        )

    rearq_templates.TemplateResponse = _template_response_compat

_rearq_url_for = rearq_templates.env.globals["url_for"]


@pass_context
def _rearq_url_for_compat(
    context: dict[str, Any], name: str, /, **path_params: Any
) -> Any:
    request: Request = context["request"]
    if name == "static":
        root_path = request.scope.get("root_path", "").rstrip("/") or "/rearq"
        asset_path = str(path_params["path"]).lstrip("/")
        return f"{root_path}/static/{asset_path}"
    return _rearq_url_for(context, name, **path_params)


rearq_templates.env.globals["url_for"] = _rearq_url_for_compat

# 配置Tortoise ORM日志等级
logger: logging.Logger = logging.getLogger("tortoise")
logger.setLevel(logging.INFO)

# 创建FastAPI实例，关闭接口文档；注册应用开始、结束事件
app: FastAPI = FastAPI(title=PROJECT_NAME, description=PROJECT_NAME, docs_url=None, redoc_url=None, lifespan=lifespan)
# 自动配置自定义中间件
register_middleware(app=app)
# 配置CORS跨域中间件
app.add_middleware(middleware_class=CORSMiddleware, allow_origins=CORSConfig.allow_origins,
                   allow_methods=CORSConfig.allow_methods, allow_headers=CORSConfig.allow_headers)

# 自动配置自定义路由
register_routers(app=app)
app.include_router(router=router)  # 根路由

# 自动配置自定义异常
register_exceptions(app=app)
# 配置低级异常
app.add_exception_handler(exc_class_or_status_code=Exception, handler=low_exception_handler)

# 配置后台管理
os.environ["ADMIN_USER_MODEL"] = "UserModel"
os.environ["ADMIN_USER_MODEL_USERNAME_FIELD"] = "username"
os.environ["ADMIN_SECRET_KEY"] = ServerConfig.secret_key
os.environ["ADMIN_SITE_NAME"] = PROJECT_NAME + "管理后台"
os.environ["ADMIN_LANGUAGE"] = "zh"
register_admin()  # 注册各模块后台管理
app.mount("/admin", admin_app)
rearq_app.set_rearq(rearq)
app.mount("/rearq", rearq_app)
