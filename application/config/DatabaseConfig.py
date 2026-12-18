"""
数据库配置
"""
from application.config import (
    PROJECT_ROOT,
    optional_env,
    required_bool,
    required_env,
    required_int,
)


def scan_models() -> list:
    """
    扫描ORM模型
    :return:
    """
    service_dir = PROJECT_ROOT / "application" / "service"
    return [
        f"application.service.{module.name}.Model"
        for module in sorted(service_dir.iterdir())
        if module.is_dir() and (module / "Model.py").is_file()
    ]


class MysqlConfig:
    """
    Mysql数据库配置
    """
    host: str = required_env("MYSQL_HOST")
    port: int = required_int("MYSQL_PORT")
    username: str = required_env("MYSQL_USERNAME")
    password: str = required_env("MYSQL_PASSWORD")
    database_name: str = required_env("MYSQL_DATABASE")
    auto_create_table: bool = required_bool("MYSQL_AUTO_CREATE_TABLE")
    models: list = scan_models()  # 扫描模型


class RedisConfig:
    """
    Redis配置
    """
    host: str = required_env("REDIS_HOST")
    port: int = required_int("REDIS_PORT")
    password: str = optional_env("REDIS_PASSWORD")
    db: int = required_int("REDIS_DB")

