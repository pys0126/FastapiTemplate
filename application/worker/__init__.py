"""ReArq任务队列及Web进程生产端。"""

import asyncio
from typing import Any
from urllib.parse import quote

from rearq import ReArq
from rearq.server.models import Job

from application.config.DatabaseConfig import RedisConfig
from application.config.WorkerConfig import WorkerConfig
from application.util.LogUtil import write_task_log

_password = f":{quote(RedisConfig.password, safe='')}@" if RedisConfig.password else ""
rearq = ReArq(
    redis_url=(
        f"redis://{_password}{RedisConfig.host}:{RedisConfig.port}/{RedisConfig.db}"
    ),
    max_jobs=WorkerConfig.max_jobs,
    job_timeout=max(1, int(WorkerConfig.job_timeout)),
    job_retry=WorkerConfig.job_retry,
    job_retry_after=WorkerConfig.job_retry_after,
)


async def create_task_pool() -> ReArq:
    """返回应用共享的ReArq客户端。"""
    return rearq


async def close_task_pool(pool: ReArq) -> None:
    """关闭ReArq的Redis连接。"""
    await pool.close()


async def enqueue_task(
    pool: ReArq | None,
    function: str,
    *args: Any,
    **kwargs: Any,
) -> Job | None:
    """提交ReArq任务；队列异常不影响当前业务请求。"""
    if pool is None:
        return None
    try:
        async with asyncio.timeout(WorkerConfig.enqueue_timeout):
            task = pool.task_map.get(function)
            if task is None:
                raise LookupError(f"task not registered: {function}")
            job_id = kwargs.pop("job_id", None)
            expires = kwargs.pop("expire", WorkerConfig.job_expires)
            return await task.delay(*args, job_id=job_id, expire=expires, **kwargs)
    except Exception as exception:
        write_task_log(
            task_name=function,
            status="failed",
            message=f"enqueue failed: {type(exception).__name__}: {exception}",
        )
        return None
