"""
Websocket工具包
"""
from application.initial.BaseEnum import WebsocketNoticeTypeEnum
from application.util.TokenUtil import get_user_id, parse_authorization_header
from application.util.RedisUtil import redis_util
from application.config import WEBSOCKET_KEY
from starlette.websockets import WebSocket
import orjson


class WebSocketUtil:
    """
    Websocket工具类
    """

    @staticmethod
    async def connect(user_id: int, websocket: WebSocket) -> bool:
        """
        创建WS连接：先校验Token、用户存在且未被禁用
        :param user_id: 用户ID
        :param websocket: Websocket对象
        :return: 连接状态
        """
        token = parse_authorization_header(websocket.headers.get("Authorization"))
        token_user_id = await get_user_id(token=token) if token else 0
        if user_id == 0 or token_user_id != user_id:
            await websocket.close(code=1008)
            return False
        # 延迟导入模型，避免应用启动阶段循环依赖
        from application.service.user.Model import UserModel

        user_model = await UserModel.filter(id=user_id).first()
        if user_model is None or user_model.is_disabled:
            await websocket.close(code=1008)
            return False
        await websocket.accept()
        return True

    @staticmethod
    async def send_message(user_id: int, message: str,
                           notice_type: WebsocketNoticeTypeEnum = WebsocketNoticeTypeEnum.MESSAGE) -> None:
        """
        发送消息
        :param user_id: 用户ID
        :param message: 消息内容
        :param notice_type: 消息类型
        :return:
        """
        try:
            key = f"{WEBSOCKET_KEY}{user_id}"
            await redis_util.set_websocket_notice(
                key=key,
                signal_key=f"{key}:signal",
                field=notice_type.value,
                value=orjson.dumps({"type": notice_type.value, "message": message}),
            )
        except Exception as exception:
            from application.util.LogUtil import write_error_log
            write_error_log(log_message=f"Websocket消息发送失败：{type(exception).__name__}: {exception}")
