"""从项目根目录的 .env 加载并校验应用配置。"""

import os
from pathlib import Path

from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parents[2]
ENV_PATH = PROJECT_ROOT / ".env"

if not ENV_PATH.is_file():
    raise FileNotFoundError(
        f"配置文件不存在: {ENV_PATH}；请先运行 ./manage.sh init 并填写配置"
    )

# 正式部署注入的环境变量优先于本地 .env；不解析其他配置文件。
load_dotenv(dotenv_path=ENV_PATH, override=False, interpolate=False)


def required_env(name: str) -> str:
    """读取必填配置；缺失或空值时给出明确提示。"""
    value = os.environ.get(name, "")
    if not value.strip():
        raise ValueError(f"请在项目根目录 .env 中配置 {name}")
    return value


def optional_env(name: str, default: str = "") -> str:
    """读取可选配置。"""
    return os.environ.get(name, default)


def required_int(name: str) -> int:
    """读取必填整数配置。"""
    value = required_env(name)
    try:
        return int(value.strip())
    except ValueError as exc:
        raise ValueError(f".env 配置 {name} 必须是整数") from exc


def required_float(name: str) -> float:
    """读取必填浮点数配置。"""
    value = required_env(name)
    try:
        return float(value.strip())
    except ValueError as exc:
        raise ValueError(f".env 配置 {name} 必须是数字") from exc


def required_bool(name: str) -> bool:
    """读取必填布尔配置。"""
    value = required_env(name).strip().lower()
    if value in {"true", "1", "yes", "on"}:
        return True
    if value in {"false", "0", "no", "off"}:
        return False
    raise ValueError(f".env 配置 {name} 必须为 true 或 false")


def optional_bool(name: str, default: bool = False) -> bool:
    """读取可选布尔配置；未配置时返回默认值。"""
    value = os.environ.get(name, "").strip().lower()
    if not value:
        return default
    return value in {"true", "1", "yes", "on"}


def required_csv(name: str) -> list[str]:
    """读取逗号分隔的列表配置。"""
    return [item.strip() for item in required_env(name).split(",") if item.strip()]


# 项目名称
PROJECT_NAME: str = required_env("PROJECT_NAME")

# Redis Key配置
CAPTCHA_KEY: str = "fastapi:captcha:"
TOKEN_KEY: str = "fastapi:token:"
WEBSOCKET_KEY: str = "fastapi:websocket:"
LOGIN_FAIL_KEY: str = "fastapi:login:fail:"
# 同一用户名连续登录失败上限与统计窗口（秒）
LOGIN_MAX_FAIL: int = 5
LOGIN_FAIL_EXPIRE: int = 900
