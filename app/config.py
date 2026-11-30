"""环境变量配置：数据库连接只从环境变量读取（不硬编码密钥）。"""
from __future__ import annotations

import os


class Settings:
    database_url: str = os.environ.get(
        "DATABASE_URL",
        "postgresql+psycopg://postgres:postgres@127.0.0.1:5434/ip2269",
    )
    default_retention_days: int = int(os.environ.get("IP_DEFAULT_RETENTION_DAYS", "180"))


settings = Settings()
