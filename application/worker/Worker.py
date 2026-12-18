"""ReArq worker生命周期回调。"""

from tortoise import Tortoise

from application.util.MysqlUtil import DATABASE_CONFIG
from application.worker import rearq


@rearq.on_startup
async def startup() -> None:
    """初始化ReArq任务使用的ORM连接。"""
    await Tortoise.init(config=DATABASE_CONFIG)


@rearq.on_shutdown
async def shutdown() -> None:
    """关闭任务使用的ORM连接。"""
    await Tortoise.close_connections()
