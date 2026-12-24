"""数据库迁移执行器：按版本号顺序执行 migrations 目录中的 SQL 文件。

每个迁移由一对可选的 SQL 文件组成：
- ``<版本号>_<名称>.sql``：正向迁移。
- ``<版本号>_<名称>.down.sql``：回滚脚本，仅在校验或回滚时需要。

执行记录保存在 ``schema_migration`` 表，通过文件 SHA256 校验检测已被修改的历史迁移。
"""

from __future__ import annotations

import re
import time
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path

MIGRATION_FILE_PATTERN = re.compile(r"^(\d{8,})_(.+)\.sql$")
TRACK_TABLE = "schema_migration"

CREATE_TRACK_TABLE_SQL = f"""
CREATE TABLE IF NOT EXISTS `{TRACK_TABLE}` (
    `id` BIGINT UNSIGNED NOT NULL AUTO_INCREMENT COMMENT '主键',
    `version` VARCHAR(32) NOT NULL COMMENT '迁移版本号',
    `name` VARCHAR(255) NOT NULL COMMENT '迁移名称',
    `checksum` CHAR(64) NOT NULL COMMENT '迁移文件 SHA256',
    `execution_ms` INT UNSIGNED NOT NULL DEFAULT 0 COMMENT '执行耗时(毫秒)',
    `applied_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '应用时间',
    PRIMARY KEY (`id`),
    UNIQUE KEY `uk_schema_migration_version` (`version`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='数据库迁移记录表'
"""


class MigrationError(Exception):
    """迁移过程中的可预期错误，直接输出给使用者。"""


@dataclass(frozen=True)
class MigrationFile:
    """迁移文件元数据。"""

    version: str
    name: str
    path: Path
    is_down: bool = False

    @property
    def source(self) -> str:
        """读取迁移脚本内容。"""
        return self.path.read_text(encoding="utf-8")

    @property
    def checksum(self) -> str:
        """文件内容哈希，用于检测已应用迁移是否被改动。"""
        return sha256(self.path.read_bytes()).hexdigest()


@dataclass(frozen=True)
class MigrationStatus:
    """单个迁移的状态快照。"""

    migration: MigrationFile
    applied: bool
    modified: bool = False
    applied_at: str = ""
    execution_ms: int = 0

    @property
    def state(self) -> str:
        """状态展示文本。"""
        if not self.applied:
            return "pending"
        return "modified" if self.modified else "applied"


def split_sql_statements(sql: str) -> list[str]:
    """把 SQL 脚本拆成单条语句。

    支持单引号、双引号、反引号以及 ``--``、``#``、``/* */`` 注释；
    不支持修改 ``DELIMITER`` 的存储过程脚本。
    """
    statements: list[str] = []
    buffer: list[str] = []
    index = 0
    length = len(sql)
    quote = ""

    def skip_line_comment(start: int) -> int:
        newline = sql.find("\n", start)
        return length if newline == -1 else newline + 1

    while index < length:
        char = sql[index]
        nxt = sql[index + 1] if index + 1 < length else ""
        if quote:
            buffer.append(char)
            if char == "\\" and quote in ("'", '"') and index + 1 < length:
                buffer.append(nxt)
                index += 2
                continue
            if char == quote:
                if nxt == quote:
                    buffer.append(nxt)
                    index += 2
                    continue
                quote = ""
            index += 1
            continue
        if char in ("'", '"', "`"):
            quote = char
            buffer.append(char)
            index += 1
            continue
        if char == "-" and nxt == "-" and (
            index + 2 >= length or sql[index + 2] in " \t\r\n"
        ):
            index = skip_line_comment(index)
            buffer.append("\n")
            continue
        if char == "#":
            index = skip_line_comment(index)
            buffer.append("\n")
            continue
        if char == "/" and nxt == "*":
            end = sql.find("*/", index + 2)
            if end == -1:
                raise MigrationError("SQL 中存在未闭合的块注释")
            index = end + 2
            buffer.append(" ")
            continue
        if char == ";":
            statement = "".join(buffer).strip()
            if statement:
                statements.append(statement)
            buffer = []
            index += 1
            continue
        buffer.append(char)
        index += 1

    if quote:
        raise MigrationError("SQL 中存在未闭合的引号")
    statement = "".join(buffer).strip()
    if statement:
        statements.append(statement)
    return statements


class MigrationRunner:
    """基于 SQL 文件的数据库迁移执行器。"""

    def __init__(self, connection, migrations_dir: Path) -> None:
        self.connection = connection
        self.migrations_dir = Path(migrations_dir)

    def discover(self) -> tuple[list[MigrationFile], dict[str, MigrationFile]]:
        """扫描迁移目录，返回按版本排序的正向迁移及回滚脚本映射。"""
        if not self.migrations_dir.is_dir():
            raise MigrationError(f"迁移目录不存在: {self.migrations_dir}")

        ups: dict[str, MigrationFile] = {}
        downs: dict[str, MigrationFile] = {}
        for path in sorted(self.migrations_dir.glob("*.sql")):
            stem = path.stem
            is_down = stem.endswith(".down")
            base_stem = stem[: -len(".down")] if is_down else stem
            matched = MIGRATION_FILE_PATTERN.match(f"{base_stem}.sql")
            if not matched:
                continue
            version, name = matched.group(1), matched.group(2)
            migration = MigrationFile(
                version=version, name=name, path=path, is_down=is_down
            )
            target = downs if is_down else ups
            if version in target:
                raise MigrationError(f"迁移版本号重复: {version}")
            target[version] = migration

        return [ups[key] for key in sorted(ups)], downs

    def ensure_track_table(self) -> None:
        """确保迁移记录表存在。"""
        with self.connection.cursor() as cursor:
            cursor.execute(CREATE_TRACK_TABLE_SQL)
        self.connection.commit()

    def applied_migrations(self) -> dict[str, dict]:
        """读取已应用迁移记录，以版本号为键。"""
        with self.connection.cursor() as cursor:
            cursor.execute(
                "SELECT `version`, `name`, `checksum`, `execution_ms`, "
                "DATE_FORMAT(`applied_at`, '%%Y-%%m-%%d %%H:%%i:%%s') "
                f"FROM `{TRACK_TABLE}` ORDER BY `version`"
            )
            rows = cursor.fetchall()
        return {
            row[0]: {
                "name": row[1],
                "checksum": row[2],
                "execution_ms": int(row[3] or 0),
                "applied_at": str(row[4] or ""),
            }
            for row in rows
        }

    def status(self) -> list[MigrationStatus]:
        """返回全部迁移文件的当前状态。"""
        self.ensure_track_table()
        ups, _ = self.discover()
        applied = self.applied_migrations()
        result: list[MigrationStatus] = []
        for migration in ups:
            record = applied.get(migration.version)
            if not record:
                result.append(MigrationStatus(migration=migration, applied=False))
                continue
            result.append(
                MigrationStatus(
                    migration=migration,
                    applied=True,
                    modified=record["checksum"] != migration.checksum,
                    applied_at=record["applied_at"],
                    execution_ms=record["execution_ms"],
                )
            )
        return result

    def up(self, target: str | None = None) -> list[MigrationFile]:
        """按版本顺序应用所有待执行的迁移，可指定目标版本。"""
        self.ensure_track_table()
        ups, _ = self.discover()
        applied = self.applied_migrations()
        self._assert_applied_files_untouched(ups, applied)

        pending = [item for item in ups if item.version not in applied]
        if target is not None:
            pending = [item for item in pending if item.version <= target]

        executed: list[MigrationFile] = []
        for migration in pending:
            self._apply(migration)
            executed.append(migration)
        return executed

    def baseline(self) -> list[MigrationFile]:
        """把当前所有迁移标记为已应用而不执行，用于接管已有数据库。"""
        self.ensure_track_table()
        ups, _ = self.discover()
        applied = self.applied_migrations()
        marked: list[MigrationFile] = []
        for migration in ups:
            if migration.version in applied:
                continue
            self._record_applied(migration, execution_ms=0)
            marked.append(migration)
        return marked

    def down(self, steps: int = 1) -> list[MigrationFile]:
        """按倒序回滚最近若干个已应用迁移，必须提供对应的 .down.sql。"""
        if steps < 1:
            raise MigrationError("回滚步数必须大于等于 1")
        self.ensure_track_table()
        ups, downs = self.discover()
        applied = self.applied_migrations()
        applied_versions = [item.version for item in ups if item.version in applied]
        selected = applied_versions[-steps:]
        if not selected:
            raise MigrationError("没有可回滚的迁移记录")

        missing = [version for version in selected if version not in downs]
        if missing:
            raise MigrationError(f"缺少回滚脚本（.down.sql）: {', '.join(missing)}")

        reverted: list[MigrationFile] = []
        for version in reversed(selected):
            down_file = downs[version]
            self._execute_file(down_file)
            with self.connection.cursor() as cursor:
                cursor.execute(
                    f"DELETE FROM `{TRACK_TABLE}` WHERE `version` = %s", (version,)
                )
            self.connection.commit()
            reverted.append(down_file)
        return reverted

    def _assert_applied_files_untouched(
        self, ups: list[MigrationFile], applied: dict[str, dict]
    ) -> None:
        """已应用的迁移文件被修改时拒绝继续执行，避免数据库与脚本不一致。"""
        changed = [
            item.version
            for item in ups
            if item.version in applied
            and applied[item.version]["checksum"] != item.checksum
        ]
        if changed:
            raise MigrationError(
                "以下已应用迁移文件内容发生变化，请核对数据库后处理: "
                + ", ".join(changed)
            )

    def _apply(self, migration: MigrationFile) -> None:
        """执行单个正向迁移并写入记录。"""
        started_at = time.monotonic()
        self._execute_file(migration)
        execution_ms = int((time.monotonic() - started_at) * 1000)
        self._record_applied(migration, execution_ms=execution_ms)

    def _record_applied(self, migration: MigrationFile, execution_ms: int) -> None:
        """写入一条迁移执行记录。"""
        with self.connection.cursor() as cursor:
            cursor.execute(
                f"INSERT INTO `{TRACK_TABLE}` (`version`, `name`, `checksum`, `execution_ms`) "
                "VALUES (%s, %s, %s, %s)",
                (migration.version, migration.name, migration.checksum, execution_ms),
            )
        self.connection.commit()

    def _execute_file(self, migration: MigrationFile) -> None:
        """在事务中逐条执行迁移脚本，失败时回滚本次已执行语句。"""
        statements = split_sql_statements(migration.source)
        try:
            with self.connection.cursor() as cursor:
                for index, statement in enumerate(statements, start=1):
                    try:
                        cursor.execute(statement)
                    except Exception as exc:
                        preview = " ".join(statement.split())[:120]
                        raise MigrationError(
                            f"迁移 {migration.path.name} 第 {index} 条语句执行失败: "
                            f"{exc}\nSQL: {preview}"
                        ) from exc
            self.connection.commit()
        except Exception:
            self.connection.rollback()
            raise
