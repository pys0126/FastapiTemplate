"""数据库迁移命令行入口，由根目录 migrate.sh 调用。"""

from __future__ import annotations

import argparse
import os
import re
import sys
from datetime import datetime
from pathlib import Path

from dotenv import dotenv_values

from migration.runner import MigrationError, MigrationRunner

PROJECT_ROOT = Path(__file__).resolve().parents[1]
ENV_PATH = PROJECT_ROOT / ".env"

NAME_PATTERN = re.compile(r"^[a-z][a-z0-9_]*$")
REQUIRED_MYSQL_KEYS = (
    "MYSQL_HOST",
    "MYSQL_PORT",
    "MYSQL_USERNAME",
    "MYSQL_PASSWORD",
    "MYSQL_DATABASE",
)

NEW_FILE_TEMPLATE = """-- 迁移名称：{name}
-- 编写正向 SQL；每个语句以分号结尾，执行不可回滚的 DDL 前请确认影响范围。
-- 如需回滚，请创建同名回滚文件：{stem}.down.sql
"""


def load_env() -> dict[str, str]:
    """读取项目 .env 中的配置，进程环境变量优先。"""
    if not ENV_PATH.is_file():
        raise MigrationError(f"配置文件不存在: {ENV_PATH}；请先运行 ./manage.sh init 并填写配置")
    values = {
        key: value
        for key, value in dotenv_values(ENV_PATH, interpolate=False).items()
        if value is not None
    }
    for key in (*REQUIRED_MYSQL_KEYS, "MIGRATION_DIR"):
        if key in os.environ:
            values[key] = os.environ[key]
    return values


def resolve_migrations_dir() -> Path:
    """读取迁移目录配置，默认 migration/migrations。"""
    env = load_env()
    configured = env.get("MIGRATION_DIR", "").strip() or "migration/migrations"
    path = Path(configured)
    return path if path.is_absolute() else (PROJECT_ROOT / path)


def connect_database():
    """按项目 .env 中的 MySQL 配置创建迁移专用数据库连接。"""
    import pymysql

    env = load_env()
    missing = [key for key in REQUIRED_MYSQL_KEYS if not env.get(key, "").strip()]
    if missing:
        raise MigrationError(f"请在项目根目录 .env 中配置: {', '.join(missing)}")
    try:
        port = int(env["MYSQL_PORT"].strip())
    except ValueError as exc:
        raise MigrationError(".env 配置 MYSQL_PORT 必须是整数") from exc
    return pymysql.connect(
        host=env["MYSQL_HOST"].strip(),
        port=port,
        user=env["MYSQL_USERNAME"].strip(),
        password=env["MYSQL_PASSWORD"],
        database=env["MYSQL_DATABASE"].strip(),
        charset="utf8mb4",
        autocommit=False,
    )


def create_migration(name: str, migrations_dir: Path) -> Path:
    """生成带时间戳版本号的新迁移文件。"""
    if not NAME_PATTERN.match(name):
        raise MigrationError("迁移名称只能使用小写字母、数字和下划线，且以字母开头")
    migrations_dir.mkdir(parents=True, exist_ok=True)
    version = datetime.now().strftime("%Y%m%d%H%M%S")
    path = migrations_dir / f"{version}_{name}.sql"
    if path.exists():
        raise MigrationError(f"迁移文件已存在: {path}")
    path.write_text(
        NEW_FILE_TEMPLATE.format(name=name, stem=path.stem), encoding="utf-8"
    )
    return path


def build_parser() -> argparse.ArgumentParser:
    """构建命令行参数解析器。"""
    parser = argparse.ArgumentParser(
        prog="migrate.sh",
        description="数据库迁移工具：按版本号顺序执行 migrations 目录中的 SQL 文件",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    up_parser = subparsers.add_parser("up", help="执行所有待应用的迁移")
    up_parser.add_argument("--target", help="只执行到指定版本号")

    subparsers.add_parser("status", help="查看迁移应用状态")
    subparsers.add_parser("baseline", help="将当前迁移标记为已应用而不执行")

    down_parser = subparsers.add_parser("down", help="回滚最近的迁移")
    down_parser.add_argument("--steps", type=int, default=1, help="回滚步数，默认 1")

    new_parser = subparsers.add_parser("new", help="创建新的迁移文件")
    new_parser.add_argument("name", help="迁移名称，如 add_order_table")
    return parser


def print_status(runner: MigrationRunner) -> None:
    """输出迁移状态表格。"""
    items = runner.status()
    if not items:
        print("没有发现迁移文件。")
        return
    print(f"{'状态':<10}{'版本号':<20}{'名称':<36}{'耗时(ms)':<12}应用时间")
    for item in items:
        migration = item.migration
        print(
            f"{item.state:<10}{migration.version:<20}{migration.name:<36}"
            f"{item.execution_ms:<12}{item.applied_at}"
        )


def run_command(args: argparse.Namespace) -> int:
    """执行命令行子命令。"""
    migrations_dir = resolve_migrations_dir()

    if args.command == "new":
        path = create_migration(args.name, migrations_dir)
        print(f"已创建迁移文件: {path}")
        return 0

    if args.command == "status":
        connection = connect_database()
        try:
            print_status(MigrationRunner(connection, migrations_dir))
        finally:
            connection.close()
        return 0

    connection = connect_database()
    try:
        runner = MigrationRunner(connection, migrations_dir)
        if args.command == "up":
            executed = runner.up(target=args.target)
            if not executed:
                print("没有待应用的迁移。")
            for migration in executed:
                print(f"已应用: {migration.version}_{migration.name}")
        elif args.command == "baseline":
            marked = runner.baseline()
            if not marked:
                print("没有需要标记的迁移。")
            for migration in marked:
                print(f"已标记为已应用: {migration.version}_{migration.name}")
        elif args.command == "down":
            reverted = runner.down(steps=args.steps)
            for migration in reverted:
                print(f"已回滚: {migration.version}_{migration.name}")
    finally:
        connection.close()
    return 0


def main(argv: list[str] | None = None) -> int:
    """命令行主入口。"""
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return run_command(args)
    except MigrationError as exc:
        print(f"迁移失败: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
