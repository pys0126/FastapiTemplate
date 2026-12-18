"""请求日志持久化工具。"""

from application.service.system.Model import SystemRequestLogModel
from application.util.LogUtil import write_error_log
from application.util.TokenUtil import get_user_id


async def write_request_log(
    token: str | None,
    request_body: str | None,
    request_ip: str,
    method: str,
    url_path: str,
    query_params: str | None,
    request_id: str,
) -> None:
    """将请求日志直接写入数据库，不提交到后台任务队列。"""
    try:
        user_id = await get_user_id(token=token) if token else None
        await SystemRequestLogModel.get_or_create(
            request_id=request_id,
            defaults={
                "user_id": user_id or None,
                "request_body": request_body,
                "request_ip": request_ip,
                "request_method": method,
                "request_path": url_path,
                "request_query": query_params,
            },
        )
    except Exception as exception:
        write_error_log(
            log_message=(
                f"请求日志写入失败，request_id={request_id}，"
                f"异常：{type(exception).__name__}: {exception}"
            )
        )
