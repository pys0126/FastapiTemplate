"""
邮箱配置
"""
from application.config import optional_env


class EmailConfig:
    email_from: str = optional_env("EMAIL_FROM")
    email_password: str = optional_env("EMAIL_PASSWORD")

    if bool(email_from.strip()) != bool(email_password.strip()):
        raise ValueError(".env 中 EMAIL_FROM 与 EMAIL_PASSWORD 必须同时填写或同时留空")
