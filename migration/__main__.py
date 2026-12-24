"""支持 python -m migration 直接运行迁移工具。"""
from migration.cli import main

if __name__ == "__main__":
    raise SystemExit(main())
