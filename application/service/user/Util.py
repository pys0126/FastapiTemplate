"""用户模块密码工具：使用 bcrypt 进行带盐哈希与校验。"""

import bcrypt

# bcrypt 计算成本，数值越大越耗时；12 为当前推荐的交互式登录成本。
BCRYPT_ROUNDS: int = 12
# bcrypt 只处理前 72 字节，超出部分直接拒绝避免静默截断。
PASSWORD_MAX_BYTES: int = 72


def encode_password(password: str) -> str:
    """
    使用 bcrypt 生成带随机盐的密码哈希
    :param password: 明文密码
    :return: 密码哈希
    """
    password_bytes: bytes = password.encode("utf-8")
    if len(password_bytes) > PASSWORD_MAX_BYTES:
        raise ValueError(f"密码长度不能超过 {PASSWORD_MAX_BYTES} 字节")
    return bcrypt.hashpw(
        password_bytes, bcrypt.gensalt(rounds=BCRYPT_ROUNDS)
    ).decode("utf-8")


def verify_password(password: str, password_hash: str | None) -> bool:
    """
    校验明文密码与存储哈希是否匹配
    :param password: 明文密码
    :param password_hash: 数据库中的密码哈希
    :return: 是否匹配
    """
    if not password_hash:
        return False
    try:
        return bcrypt.checkpw(
            password.encode("utf-8"), password_hash.encode("utf-8")
        )
    except (ValueError, TypeError):
        return False
