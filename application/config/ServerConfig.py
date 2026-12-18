"""
服务器配置
"""
from pathlib import Path
from application.config import (
    PROJECT_ROOT,
    required_csv,
    required_env,
    required_int,
)


class ServerConfig:
    # 服务器配置项
    host: str = required_env("SERVER_HOST")
    port: int = required_int("SERVER_PORT")
    workers: int = required_int("SERVER_WORKERS")

    # 其他配置项
    # 相对路径固定以项目目录为基准，避免从其他目录启动时写到意外位置。
    _log_dir: str = required_env("LOG_DIR")
    log_dir: str = str(
        (PROJECT_ROOT / Path(_log_dir)).resolve()
        if not Path(_log_dir).is_absolute()
        else Path(_log_dir).resolve()
    )
    # Token过期时间，默认7天
    token_expire: int = required_int("TOKEN_EXPIRE")
    secret_key: str = required_env("SECRET_KEY")
    captcha_expire: int = required_int("CAPTCHA_EXPIRE")

    file_max_size: int = required_int("FILE_MAX_SIZE")

    # 默认超级管理员
    super_admin_username: str = required_env("SUPER_ADMIN_USERNAME")
    super_admin_password: str = required_env("SUPER_ADMIN_PASSWORD")


class CORSConfig:
    allow_origins: list = required_csv("CORS_ALLOW_ORIGINS")
    allow_methods: list = required_csv("CORS_ALLOW_METHODS")
    allow_headers: list = required_csv("CORS_ALLOW_HEADERS")
