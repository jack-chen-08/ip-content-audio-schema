"""在临时空库上跑一遍真实运维动作：upgrade head -> alembic check -> downgrade -1 -> upgrade head。

每一步都打印当时的表清单与枚举类型清单，证明回退真的把东西删干净了。
库用完即删，不污染 ip2269。
"""
from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from alembic import command  # noqa: E402
from sqlalchemy import create_engine, inspect, text  # noqa: E402

from tests.conftest import alembic_config, drop_db, make_temp_db  # noqa: E402


def snapshot(url: str) -> str:
    engine = create_engine(url, future=True)
    try:
        tables = sorted(inspect(engine).get_table_names())
        with engine.connect() as conn:
            enums = [
                r[0]
                for r in conn.execute(text("SELECT typname FROM pg_type WHERE typtype = 'e' ORDER BY typname"))
            ]
            ver = None
            if "alembic_version" in tables:
                ver = conn.execute(text("SELECT version_num FROM alembic_version")).scalar()
        return "  tables = %s\n  enums  = %s\n  alembic_version = %s" % (tables, enums, ver)
    finally:
        engine.dispose()


def main() -> int:
    name, url = make_temp_db("ip2269_cycle")
    print("临时库: %s" % name)
    cfg = alembic_config(url)
    try:
        print("\n[1] 迁移前（空库）")
        print(snapshot(url))

        print("\n[2] alembic upgrade head")
        command.upgrade(cfg, "head")
        print(snapshot(url))

        print("\n[3] alembic check（零漂移）")
        command.check(cfg)
        print("  No new upgrade operations detected.")

        print("\n[4] alembic downgrade -1")
        command.downgrade(cfg, "-1")
        print(snapshot(url))

        print("\n[5] alembic upgrade head（回退后再次升级，验证可循环）")
        command.upgrade(cfg, "head")
        print(snapshot(url))

        print("\n[6] alembic current")
        command.current(cfg)
        print("\nRESULT: PASS")
        return 0
    finally:
        drop_db(name)
        print("\n临时库已删除: %s" % name)


if __name__ == "__main__":
    raise SystemExit(main())
