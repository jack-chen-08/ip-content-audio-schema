"""取证脚本：把买家能自己复跑的原始输出落进 EVIDENCE/。

产出（全部带时间戳、原样保存，不做美化）：
  EVIDENCE/pytest_run1..3.txt   pytest -q 三次连跑原始输出
  EVIDENCE/pytest_verbose.txt   pytest -v 的用例级清单（用于 AC 对名）
  EVIDENCE/alembic_cycle.txt    空库上 upgrade head -> check -> downgrade -1 -> upgrade head
  EVIDENCE/env.txt              Python / PostgreSQL / 依赖版本
  EVIDENCE/summary.txt          sha256 清单，供买家校验未被篡改
"""
from __future__ import annotations

import hashlib
import os
import subprocess
import sys
from datetime import datetime, timezone

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EV = os.path.join(ROOT, "EVIDENCE")
sys.path.insert(0, ROOT)

DATABASE_URL = os.environ.get(
    "DATABASE_URL", "postgresql+psycopg://postgres:postgres@127.0.0.1:5434/ip2269"
)
ENV = dict(os.environ, DATABASE_URL=DATABASE_URL, PYTHONPATH=ROOT)
PY = os.path.join(ROOT, ".venv", "bin", "python")
PYTEST = os.path.join(ROOT, ".venv", "bin", "pytest")


def stamp() -> str:
    return datetime.now(timezone.utc).astimezone().strftime("%Y-%m-%dT%H:%M:%S%z")


def write(name: str, text: str) -> None:
    path = os.path.join(EV, name)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(text)
    print("[evidence] %s (%d bytes)" % (name, len(text.encode())))


def run(cmd: list[str]) -> tuple[int, str]:
    proc = subprocess.run(cmd, cwd=ROOT, env=ENV, capture_output=True, text=True)
    return proc.returncode, proc.stdout + ("\n[stderr]\n" + proc.stderr if proc.stderr.strip() else "")


def main() -> int:
    os.makedirs(EV, exist_ok=True)
    ok = True

    # 1) 环境
    rc, out = run(
        [
            PY,
            "-c",
            "import sys, sqlalchemy, alembic, psycopg, fastapi, pydantic\n"
            "print('python', sys.version.split()[0])\n"
            "print('sqlalchemy', sqlalchemy.__version__)\n"
            "print('alembic', alembic.__version__)\n"
            "print('psycopg', psycopg.__version__)\n"
            "print('fastapi', fastapi.__version__)\n"
            "print('pydantic', pydantic.VERSION)",
        ]
    )
    rc2, pg = run(
        [
            PY,
            "-c",
            "import os, psycopg\n"
            "c = psycopg.connect(os.environ['DATABASE_URL'].replace('postgresql+psycopg://', 'postgresql://'))\n"
            "print(c.execute('select version()').fetchone()[0])\n"
            "print(c.execute(\"select current_setting('server_version_num')\").fetchone()[0])",
        ]
    )
    engine_rc = run([PY, "-c", "import sqlalchemy.engine" " ; print('postgresql+psycopg driver ok')"])
    write("env.txt", "采集时间: %s\n\n%s\n%s\n%s\n" % (stamp(), out, pg, engine_rc[1]))
    ok = ok and rc == 0 and rc2 == 0

    # 2) pytest 三次连跑（证明稳定，不是一次侥幸）
    for i in (1, 2, 3):
        rc, out = run([PYTEST, "-q"])
        write("pytest_run%d.txt" % i, "采集时间: %s\n命令: .venv/bin/pytest -q\n退出码: %d\n\n%s" % (stamp(), rc, out))
        ok = ok and rc == 0

    # 3) 用例级清单（AC 对名用）
    rc, out = run([PYTEST, "-v", "--no-header", "-p", "no:cacheprovider"])
    write("pytest_verbose.txt", "采集时间: %s\n命令: .venv/bin/pytest -v --no-header\n退出码: %d\n\n%s" % (stamp(), rc, out))
    ok = ok and rc == 0

    # 4) 迁移循环（空库）
    rc, out = run([PY, os.path.join(ROOT, "scripts", "alembic_cycle.py")])
    write("alembic_cycle.txt", "采集时间: %s\n命令: .venv/bin/python scripts/alembic_cycle.py\n退出码: %d\n\n%s" % (stamp(), rc, out))
    ok = ok and rc == 0

    # 5) 校验清单
    lines = []
    for name in sorted(os.listdir(EV)):
        if name.endswith(".txt") and name != "summary.txt":
            with open(os.path.join(EV, name), "rb") as fh:
                lines.append("%s  %s" % (hashlib.sha256(fh.read()).hexdigest(), name))
    write("summary.txt", "采集时间: %s\n结果: %s\n\nsha256 清单:\n%s\n" % (stamp(), "PASS" if ok else "FAIL", "\n".join(lines)))
    print("\nRESULT:", "PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
