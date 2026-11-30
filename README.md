# S5-IP-001 个人 IP 内容项目与音频文件表

仓库：<https://github.com/jack-chen-08/ip-content-audio-schema>（公开，克隆后按「怎么复跑」三节即可重跑全部用例）

PostgreSQL 16 上的两张表（`ip_projects` / `ip_audio_files`）＋ **Alembic 可逆迁移** ＋ 约束/枚举的**可复跑测试**。
不依赖 SQLite、不 mock 数据库，全部用例打真实 PG。

## 交付物

| 文件 | 作用 |
|---|---|
| `app/models.py` | 两张表 ORM 定义：统一审计列、4 个 PG 原生枚举、软删除、部分唯一索引 |
| `app/schemas.py` | Pydantic v2 入参校验（枚举白名单 + sha256 64 位十六进制） |
| `app/main.py` | 薄接口层：`POST/GET /api/ip/projects`、`/api/ip/audio-files`、`/healthz` |
| `alembic/versions/0001_ip_content_tables.py` | 手写迁移，**downgrade 显式 DROP 四个枚举** |
| `tests/` | 14 个用例，AC1–AC4 逐条对应 |
| `scripts/alembic_cycle.py` | 空库上跑 upgrade → check → downgrade → upgrade 全循环 |
| `scripts/run_evidence.py` | 一键生成 `EVIDENCE/` 下全部原始输出 + sha256 清单 |
| `EVIDENCE/` | 已生成的取证文件（买家可先看，再自己复跑比对） |

## 表结构要点

`ip_projects`
- 审计列：`id`(uuid) / `org_id` / `site_id` / `created_at` / `created_by` / `updated_at` / `deleted_at`
- 业务列：`title`、`content_type`(枚举)、`guest_names`(text[])、`host_name`、`status`(枚举)、`consent_status`(枚举)、`owner_id`、`retention_until`（默认 `created_at::date + 180 天`）
- 索引：`(org_id, status)`；软删除行保留，不物理删

`ip_audio_files`
- 关联 `project_id` → `ip_projects.id`（`ON DELETE CASCADE`）
- `storage_key` 唯一、`sha256` 检查约束 `^[0-9a-f]{64}$`、`size_bytes`/`duration_ms` 非负
- **部分唯一索引** `uq_ip_audio_files_project_sha256_active (project_id, sha256) WHERE deleted_at IS NULL`
  → 同一项目内重复素材被拒；软删除后重新上传不拦

## 验收标准对应（AC → 测试）

| AC | 要求 | 对应用例 | 证据文件 |
|---|---|---|---|
| AC1 | 空库可 `upgrade head`，也可 `downgrade -1` 干净回退 | `test_ac1_upgrade_then_downgrade_on_empty_db` | `EVIDENCE/alembic_cycle.txt`、`EVIDENCE/pytest_run1..3.txt` |
| AC2 | `alembic check` 零漂移 | `test_ac2_alembic_check_no_drift`、`test_ac2_check_would_catch_drift`（反证：人为加列必须报错） | `EVIDENCE/alembic_cycle.txt` 第 [3] 段 |
| AC3 | 同项目重复 sha256 被唯一约束拒绝 | `test_ac3_duplicate_sha256_same_project_rejected`、`test_ac3_same_sha256_allowed_across_projects`、`test_ac3_soft_deleted_row_does_not_block_reupload`、`test_ac3_index_is_partial_unique` | `EVIDENCE/pytest_verbose.txt` |
| AC4 | status / consent_status 越界值被拒 | `test_ac4_db_rejects_invalid_status`、`test_ac4_db_rejects_invalid_consent_status`、`test_ac4_all_enum_values_accepted`、`test_ac4_schema_rejects_invalid_enum[3 组]`、`test_ac4_schema_accepts_valid_enum` | 同上 |

## 怎么复跑（买家侧，三条命令）

```bash
cd 2269_ip_content_tables
export DATABASE_URL='postgresql+psycopg://<user>:<pass>@<host>:5432/<db>'
./.venv/bin/pip install -r requirements.txt   # 已有 venv 可跳过
./.venv/bin/python scripts/run_evidence.py    # 重跑全部用例并重新生成 EVIDENCE/
```

期望最后一行：`RESULT: PASS`，并看到 `14 passed`。

单独跑迁移循环：

```bash
./.venv/bin/python scripts/alembic_cycle.py
```

脚本会自建临时库、跑完即删，**不会动你现有的库**。若你的 PG 账号无 `CREATEDB` 权限，
把 `DATABASE_URL` 指向一个可建库的账号，或改用 `tests/conftest.py` 里的 `migrated_url` 指向已建好的库。

## 环境

Python 3.12 / PostgreSQL 16.16 / SQLAlchemy 2.0.36 / Alembic 1.14.0 / psycopg 3.2.3 / FastAPI 0.115.6 / Pydantic 2.10.4
（原始版本戳见 `EVIDENCE/env.txt`。）
