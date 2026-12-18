from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from tortoise import Tortoise

from application.config.DatabaseConfig import MysqlConfig
from application.util.MysqlUtil import DATABASE_CONFIG
from application.util import create_initial_user
from application.util.RedisUtil import redis_util
from application.worker import close_task_pool, create_task_pool


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    """
    主应用启动、关闭事件
    :param app: FastAPI应用
    :return:
    """
    # 明确先初始化ORM，避免异步注册的Tortoise lifespan晚于业务初始化执行。
    await Tortoise.init(config=DATABASE_CONFIG)
    if MysqlConfig.auto_create_table:
        await Tortoise.generate_schemas()

    # Web进程只负责向Redis提交任务，任务由独立ReArq worker消费
    task_pool = await create_task_pool()
    app.state.task_pool = task_pool
    try:
        # 创建初始用户（如果没有）
        await create_initial_user()
        yield
    finally:
        try:
            await close_task_pool(pool=task_pool)
        finally:
            try:
                await redis_util.clean()
            finally:
                await Tortoise.close_connections()
