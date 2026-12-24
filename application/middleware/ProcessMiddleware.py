import json
from urllib.parse import parse_qsl, urlencode

from fastapi import Request, Response
from starlette.background import BackgroundTask, BackgroundTasks
from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.requests import ClientDisconnect

from application.config import optional_bool
from application.util.RequestLogUtil import write_request_log
from application.util.StringUtil import random_uuid
from application.util.TokenUtil import parse_authorization_header

# 跳过、允许的请求方法（除开GET）
SKIP_LOG_METHODS: set[str] = {"OPTIONS"}
BODY_LOG_METHODS: set[str] = {"POST", "PUT", "PATCH"}
# 允许的请求体类型
BODY_LOG_CONTENT_TYPES: tuple[str, ...] = (
    "application/json",
    "application/x-www-form-urlencoded",
)
# 不记录请求体的认证类路径
SENSITIVE_BODY_PATHS: set[str] = {"/user/login", "/user/register"}
# 敏感字段名包含以下关键词时统一脱敏
SENSITIVE_KEYWORDS: tuple[str, ...] = (
    "password",
    "passwd",
    "pwd",
    "secret",
    "token",
    "captcha",
    "authorization",
)
# 完全敏感的字段名
SENSITIVE_EXACT_KEYS: set[str] = {"code", "verify_code"}
# 允许的请求体大小（字节）
MAX_LOG_BODY_SIZE: int = 4096
REDACTED_VALUE: str = "***"


def _is_sensitive_key(key: str) -> bool:
    """判断字段名是否属于需要脱敏的敏感字段。"""
    normalized = key.strip().lower()
    if normalized in SENSITIVE_EXACT_KEYS:
        return True
    return any(keyword in normalized for keyword in SENSITIVE_KEYWORDS)


def _sanitize_value(value):
    """递归脱敏 JSON 结构中的敏感字段。"""
    if isinstance(value, dict):
        return {
            key: (
                REDACTED_VALUE
                if _is_sensitive_key(str(key))
                else _sanitize_value(item)
            )
            for key, item in value.items()
        }
    if isinstance(value, list):
        return [_sanitize_value(item) for item in value]
    return value


def sanitize_request_body(body: str, content_type: str) -> str:
    """
    对请求体中的敏感字段脱敏后再记录
    :param body: 原始请求体文本
    :param content_type: 请求 Content-Type
    :return: 脱敏后的日志文本
    """
    if content_type.startswith("application/json"):
        try:
            data = json.loads(body)
        except (ValueError, TypeError):
            return "[UNLOGGABLE_BODY]"
        return json.dumps(_sanitize_value(data), ensure_ascii=False)
    if content_type.startswith("application/x-www-form-urlencoded"):
        try:
            pairs = parse_qsl(body, keep_blank_values=True)
        except ValueError:
            return "[UNLOGGABLE_BODY]"
        return urlencode(
            [
                (key, REDACTED_VALUE if _is_sensitive_key(key) else value)
                for key, value in pairs
            ]
        )
    return "[BODY_REDACTED]"


def sanitize_query_string(query: str) -> str | None:
    """
    对 URL 查询参数中的敏感字段脱敏
    :param query: 原始查询字符串
    :return: 脱敏后的查询字符串，空值返回 None
    """
    if not query:
        return None
    pairs = parse_qsl(query, keep_blank_values=True)
    return urlencode(
        [
            (key, REDACTED_VALUE if _is_sensitive_key(key) else value)
            for key, value in pairs
        ]
    )


class ProcessMiddleware(BaseHTTPMiddleware):
    """请求响应相关中间件类"""

    async def dispatch(
        self, request: Request, call_next: RequestResponseEndpoint
    ) -> Response:
        """
        请求响应中间件处理器
        :param request: 请求对象
        :param call_next: 请求处理器
        :return: 响应对象
        """
        # 预处理OPTIONS请求、admin路径不记录
        if request.method in SKIP_LOG_METHODS or "admin" in request.url.path:
            return await call_next(request)
        # 生成请求ID
        request_id: str = random_uuid(delimiter=True)
        # 请求处理
        log_task = await ProcessMiddleware.request_dispatch(
            request=request, request_id=request_id
        )
        try:
            response: Response = await call_next(request)
        except Exception:
            # 异常请求没有正常响应，仍尝试直接写入请求日志。
            if log_task is not None:
                await log_task()
            raise
        # 请求头添加请求ID
        response.headers.update({"x-request-id": request_id})
        if log_task is not None:
            # 在响应发送完成后直接写数据库，不占用ReArq任务记录。
            if response.background is None:
                response.background = log_task
            else:
                response.background = BackgroundTasks(
                    [log_task, response.background]
                )
        return response

    @staticmethod
    async def request_dispatch(
        request: Request, request_id: str
    ) -> BackgroundTask | None:
        """
        请求处理器
        :param request: 请求对象
        :param request_id: 请求ID
        :return: 响应发送后执行的日志写入任务
        """
        # 获取真实请求IP
        request_ip: str = ProcessMiddleware.get_client_ip(request=request)
        request_body: str | None = await ProcessMiddleware.get_request_body(
            request=request
        )
        # 请求日志直接写入业务数据库，不进入ReArq队列；Token 仅用于解析用户ID。
        return BackgroundTask(
            write_request_log,
            token=parse_authorization_header(request.headers.get("authorization")),
            request_body=request_body,
            request_ip=request_ip,
            method=request.method,
            url_path=request.url.path,
            query_params=sanitize_query_string(request.url.query),
            request_id=request_id,
        )

    @staticmethod
    def get_client_ip(request: Request) -> str:
        """
        获取客户端IP；仅当部署在可信代理后才采用 X-Forwarded-For
        :param request: 请求对象
        :return:
        """
        if optional_bool("TRUST_PROXY_HEADERS"):
            forwarded_for: str | None = request.headers.get("x-forwarded-for")
            if forwarded_for:
                return forwarded_for.split(",", 1)[0].strip()
        if request.client is None:
            return ""
        return request.client.host

    @staticmethod
    async def get_request_body(request: Request) -> str | None:
        """
        获取用于日志记录的请求体，并对敏感路径和敏感字段脱敏。
        :param request: 请求对象
        :return:
        """
        if request.method not in BODY_LOG_METHODS:
            return None
        if request.url.path.rstrip("/") in SENSITIVE_BODY_PATHS:
            return None
        content_length: str | None = request.headers.get("content-length")
        if content_length is None:
            return None
        try:
            body_size: int = int(content_length)
        except ValueError:
            return None
        if body_size > MAX_LOG_BODY_SIZE:
            return "BODY_TOO_LARGE"
        content_type: str = request.headers.get("content-type", "").lower()
        if not content_type.startswith(BODY_LOG_CONTENT_TYPES):
            return "FILE" if content_type.startswith("multipart/") else None
        try:
            body_text: str = (await request.body()).decode("utf-8")
        except UnicodeDecodeError:
            return "FILE"
        except (ClientDisconnect, ValueError):
            return None
        if not body_text:
            return None
        return sanitize_request_body(body_text, content_type)
