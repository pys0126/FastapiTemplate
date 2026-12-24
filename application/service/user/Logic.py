from typing import Optional
from application.config import (
    LOGIN_FAIL_EXPIRE,
    LOGIN_FAIL_KEY,
    LOGIN_MAX_FAIL,
)
from application.service.user.Model import UserModel
from application.util.RedisUtil import redis_util
from application.util.TokenUtil import generate_token
from application.initial.BaseEnum import StatusCodeEnum
from application.exception.BasicException import BasicException
from application.service.user.Entity import UserAdd, UserLogin, UserOut
from application.service.user.Util import (
    PASSWORD_MAX_BYTES,
    encode_password,
    verify_password,
)
from application.util.StringUtil import is_valid_password

# 用户不存在时也执行一次 bcrypt 校验，避免通过响应耗时枚举用户名。
_DUMMY_PASSWORD_HASH: str = "$2b$12$enyZGFoCvnduFL3ne6d4luN1Ca4r5F0fsc35p0YXlG.zOJx9GNK4e"


def _login_fail_key(username: str) -> str:
    """登录失败计数在 Redis 中的键名。"""
    return f"{LOGIN_FAIL_KEY}{username}"


async def _ensure_login_not_locked(username: str) -> None:
    """连续登录失败达到上限时拒绝继续尝试。"""
    failure_count = await redis_util.get_value(key=_login_fail_key(username))
    if failure_count is None:
        return
    try:
        locked = int(failure_count) >= LOGIN_MAX_FAIL
    except ValueError:
        locked = False
    if locked:
        raise BasicException(status_code=StatusCodeEnum.LOGIN_TOO_MANY_ERROR)


async def _record_login_failure(username: str) -> None:
    """记录一次登录失败。"""
    await redis_util.increase_value(
        key=_login_fail_key(username), ex=LOGIN_FAIL_EXPIRE
    )


async def _clear_login_failure(username: str) -> None:
    """登录成功后清除失败计数。"""
    await redis_util.delete_by_key(key=_login_fail_key(username))


async def register(user_add: UserAdd) -> None:
    """
    注册用户
    :param user_add: 用户输入信息
    :return:
    """
    # 判断用户名是否已存在
    if await UserModel.exists(username=user_add.username):
        raise BasicException(status_code=StatusCodeEnum.ALREADY_EXIST_ERROR)
    # 验证密码格式
    if not is_valid_password(text=user_add.password) or len(
        user_add.password.encode("utf-8")
    ) > PASSWORD_MAX_BYTES:
        raise BasicException(status_code=StatusCodeEnum.PASSWORD_FORMAT_ERROR)
    # 只保存用户资料和加密后的密码，未提交的可选资料使用模型默认值
    user_dict: dict = user_add.model_dump(mode="json", exclude_none=True)
    user_dict["password"] = encode_password(password=user_add.password)
    # 存入数据
    if not await UserModel.create(**user_dict):
        raise BasicException(status_code=StatusCodeEnum.SERVER_BUSY)


async def login(user_login: UserLogin) -> str:
    """
    登录
    :param user_login: 用户输入信息
    :return: Token
    """
    # 验证密码格式
    if not is_valid_password(text=user_login.password):
        raise BasicException(status_code=StatusCodeEnum.PASSWORD_FORMAT_ERROR)
    await _ensure_login_not_locked(user_login.username)
    user_model: Optional[UserModel] = await UserModel.filter(username=user_login.username).first()
    # 用户名不存在时同样执行哈希校验，并返回统一错误提示防止枚举
    if user_model is None:
        verify_password(user_login.password, _DUMMY_PASSWORD_HASH)
        await _record_login_failure(user_login.username)
        raise BasicException(status_code=StatusCodeEnum.PASSWORD_ERROR)
    # 密码验证
    if not verify_password(user_login.password, user_model.password):
        await _record_login_failure(user_login.username)
        raise BasicException(status_code=StatusCodeEnum.PASSWORD_ERROR)
    # 密码正确后再检查禁用状态，避免泄露账号状态
    if user_model.is_disabled:
        raise BasicException(status_code=StatusCodeEnum.USER_DISABLED)
    await _clear_login_failure(user_login.username)
    # 生成Token
    return await generate_token(user_id=user_model.id)


async def get_profile(user_model: UserModel) -> UserOut:
    """
    获取当前登录用户的公开资料。
    :param user_model: 鉴权依赖读取的当前用户
    :return: 当前用户资料
    """
    return UserOut(**user_model.to_dict())
