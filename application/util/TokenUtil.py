"""
Token工具包：JWT 携带过期时间与会话标识，Redis 保存当前有效会话。
"""
import hmac
from typing import Optional

import jwt

from application.config import TOKEN_KEY
from application.util.TimeUtil import now_timestamp
from application.util.RedisUtil import redis_util
from application.config.ServerConfig import ServerConfig
from application.util.StringUtil import random_uuid

TOKEN_ALGORITHM: str = "HS256"
REQUIRED_CLAIMS: tuple[str, ...] = ("exp", "iat", "jti", "user_id")


def parse_authorization_header(value: Optional[str]) -> str:
    """
    从 Authorization 请求头中提取 Token，兼容 Bearer 前缀
    :param value: Authorization 请求头原始值
    :return: 纯 Token 字符串，缺失时为空字符串
    """
    if not value:
        return ""
    token = value.strip()
    if token.lower().startswith("bearer "):
        token = token[7:].strip()
    return token


def _decode_token(token: str) -> Optional[dict]:
    """解码并校验 JWT 签名、过期时间与必需声明。"""
    try:
        return jwt.decode(
            jwt=token,
            key=ServerConfig.secret_key,
            algorithms=[TOKEN_ALGORITHM],
            options={"require": list(REQUIRED_CLAIMS)},
        )
    except jwt.PyJWTError:
        return None


async def generate_token(user_id: int) -> str:
    """
    根据用户ID生成带过期时间的Token
    :param user_id: 用户id
    :return: token
    """
    issued_at: int = now_timestamp()
    token_id: str = random_uuid(delimiter=True)
    payload: dict = {
        "user_id": user_id,
        "jti": token_id,
        "iat": issued_at,
        "exp": issued_at + ServerConfig.token_expire,
    }
    token: str = jwt.encode(
        payload=payload, key=ServerConfig.secret_key, algorithm=TOKEN_ALGORITHM
    )
    # 同一用户只保留一个有效会话，新登录会使旧 Token 失效
    await redis_util.set_value(
        key=TOKEN_KEY + str(user_id), value=token_id, ex=ServerConfig.token_expire
    )
    return token


async def verify_token(token: str) -> bool:
    """
    验证token是否有效
    :param token: token
    :return: bool
    """
    return await get_user_id(token=token) != 0


async def clear_token(user_id: int) -> bool:
    """
    清除用户当前会话
    :param user_id: user_id
    :return: 是否存在并成功清除
    """
    key: str = TOKEN_KEY + str(user_id)
    redis_token_id: Optional[str] = await redis_util.get_value(key=key)
    if redis_token_id is None:
        return False
    await redis_util.delete_by_key(key=key)
    return True


async def get_user_id(token: Optional[str]) -> int:
    """
    获取token对应的用户id
    :param token: token 或带 Bearer 前缀的请求头值
    :return: 用户id | 0
    """
    normalized_token: str = parse_authorization_header(token)
    if not normalized_token:
        return 0
    payload: Optional[dict] = _decode_token(normalized_token)
    if payload is None:
        return 0
    try:
        user_id: int = int(payload["user_id"])
        token_id: str = str(payload["jti"])
    except (KeyError, TypeError, ValueError):
        return 0
    redis_token_id: Optional[str] = await redis_util.get_value(
        key=TOKEN_KEY + str(user_id)
    )
    if not redis_token_id or not hmac.compare_digest(redis_token_id, token_id):
        return 0
    return user_id
