"""数据库迁移工具测试，使用内存假连接，不依赖真实数据库。"""

import tempfile
import unittest
from pathlib import Path

from migration.runner import MigrationError, MigrationRunner, split_sql_statements


class FakeCursor:
    """模拟 pymysql 游标，记录执行过的 SQL 并维护迁移记录表。"""

    def __init__(self, connection: "FakeConnection") -> None:
        self.connection = connection
        self.rows: list[tuple] = []

    def __enter__(self) -> "FakeCursor":
        return self

    def __exit__(self, *args) -> None:
        return None

    def execute(self, sql: str, params: tuple | None = None) -> None:
        normalized = " ".join(sql.split())
        if normalized.startswith("SELECT `version`"):
            self.rows = [
                (
                    version,
                    record["name"],
                    record["checksum"],
                    record["execution_ms"],
                    record["applied_at"],
                )
                for version, record in sorted(self.connection.records.items())
            ]
        elif normalized.startswith("INSERT INTO `schema_migration`"):
            version, name, checksum, execution_ms = params
            self.connection.records[version] = {
                "name": name,
                "checksum": checksum,
                "execution_ms": execution_ms,
                "applied_at": "2026-12-24 00:00:00",
            }
        elif normalized.startswith("DELETE FROM `schema_migration`"):
            self.connection.records.pop(params[0], None)
        else:
            self.connection.statements.append(sql)

    def fetchall(self) -> list[tuple]:
        return self.rows


class FakeConnection:
    """模拟数据库连接，支持提交、回滚与游标上下文。"""

    def __init__(self) -> None:
        self.records: dict[str, dict] = {}
        self.statements: list[str] = []
        self.rollbacks = 0

    def cursor(self) -> FakeCursor:
        return FakeCursor(self)

    def commit(self) -> None:
        return None

    def rollback(self) -> None:
        self.rollbacks += 1


class SplitSqlStatementsTest(unittest.TestCase):
    """验证 SQL 脚本拆分规则。"""

    def test_splits_statements_and_keeps_semicolon_in_string(self) -> None:
        sql = "SELECT 'a;b'; INSERT INTO t VALUES (1);"
        self.assertEqual(
            split_sql_statements(sql), ["SELECT 'a;b'", "INSERT INTO t VALUES (1)"]
        )

    def test_ignores_comments(self) -> None:
        sql = "-- 行注释; 忽略\n# 井号注释\n/* 块注释; */ SELECT 1;\n"
        self.assertEqual(split_sql_statements(sql), ["SELECT 1"])

    def test_handles_backtick_and_escaped_quote(self) -> None:
        sql = "SELECT `a;b` FROM t WHERE name = 'it\\'s; ok';"
        self.assertEqual(
            split_sql_statements(sql),
            ["SELECT `a;b` FROM t WHERE name = 'it\\'s; ok'"],
        )

    def test_unclosed_quote_raises(self) -> None:
        with self.assertRaises(MigrationError):
            split_sql_statements("SELECT 'unclosed")


class MigrationRunnerTest(unittest.TestCase):
    """验证迁移发现、执行、回滚和校验逻辑。"""

    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.migrations_dir = Path(self.temp_dir.name)
        self.connection = FakeConnection()

    def tearDown(self) -> None:
        self.temp_dir.cleanup()

    def write_migration(self, version: str, name: str, sql: str, down: str = "") -> None:
        (self.migrations_dir / f"{version}_{name}.sql").write_text(sql, encoding="utf-8")
        if down:
            (self.migrations_dir / f"{version}_{name}.down.sql").write_text(
                down, encoding="utf-8"
            )

    def test_discovers_sorted_files_and_down_scripts(self) -> None:
        self.write_migration("20260101000001", "first", "SELECT 1;")
        self.write_migration("20260101000002", "second", "SELECT 2;", "SELECT 1;")
        (self.migrations_dir / "notes.sql").write_text("SELECT 0;", encoding="utf-8")

        ups, downs = MigrationRunner(self.connection, self.migrations_dir).discover()
        self.assertEqual([item.version for item in ups], ["20260101000001", "20260101000002"])
        self.assertEqual(list(downs), ["20260101000002"])

    def test_up_applies_pending_migrations_in_order(self) -> None:
        self.write_migration("20260101000001", "first", "CREATE TABLE a (id INT);")
        self.write_migration("20260101000002", "second", "CREATE TABLE b (id INT);")
        runner = MigrationRunner(self.connection, self.migrations_dir)

        executed = runner.up()
        self.assertEqual([item.name for item in executed], ["first", "second"])
        self.assertEqual(sorted(self.connection.records), ["20260101000001", "20260101000002"])
        self.assertEqual(len(self.connection.statements), 3)  # 建表语句 + 建记录表语句

        self.assertEqual(runner.up(), [])

    def test_up_rejects_modified_applied_migration(self) -> None:
        self.write_migration("20260101000001", "first", "SELECT 1;")
        runner = MigrationRunner(self.connection, self.migrations_dir)
        runner.up()

        self.write_migration("20260101000001", "first", "SELECT 2;")
        with self.assertRaises(MigrationError):
            runner.up()
        statuses = runner.status()
        self.assertEqual(statuses[0].state, "modified")

    def test_failed_migration_rolls_back_and_stops(self) -> None:
        self.write_migration("20260101000001", "first", "SELECT 1;")

        class FailingCursor(FakeCursor):
            def execute(self, sql: str, params: tuple | None = None) -> None:
                if sql.strip() == "SELECT 1":
                    raise RuntimeError("boom")
                super().execute(sql, params)

        class FailingConnection(FakeConnection):
            def cursor(self) -> FakeCursor:
                return FailingCursor(self)

        connection = FailingConnection()
        runner = MigrationRunner(connection, self.migrations_dir)
        with self.assertRaises(MigrationError):
            runner.up()
        self.assertEqual(connection.records, {})
        self.assertGreaterEqual(connection.rollbacks, 1)

    def test_down_requires_and_runs_down_script(self) -> None:
        self.write_migration("20260101000001", "first", "SELECT 1;", "SELECT 0;")
        self.write_migration("20260101000002", "second", "SELECT 2;")
        runner = MigrationRunner(self.connection, self.migrations_dir)
        runner.up()

        with self.assertRaises(MigrationError):
            runner.down()

        (self.migrations_dir / "20260101000002_second.down.sql").write_text(
            "SELECT 3;", encoding="utf-8"
        )
        reverted = runner.down(steps=2)
        self.assertEqual([item.name for item in reverted], ["second", "first"])
        self.assertEqual(self.connection.records, {})

    def test_baseline_marks_existing_migrations(self) -> None:
        self.write_migration("20260101000001", "first", "SELECT 1;")
        runner = MigrationRunner(self.connection, self.migrations_dir)

        marked = runner.baseline()
        self.assertEqual(len(marked), 1)
        self.assertNotIn("SELECT 1", self.connection.statements)
        self.assertEqual(list(self.connection.records), ["20260101000001"])
        self.assertEqual(runner.up(), [])


if __name__ == "__main__":
    unittest.main()
