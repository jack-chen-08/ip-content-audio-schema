"""0001 个人 IP 内容项目与音频文件表

Revision ID: 0001
Revises:
Create Date: 2026-11-30

本迁移由 alembic autogenerate 生成后人工收紧：
- 唯一约束改为「部分唯一索引」：同一 project 内 sha256 唯一，软删除记录不参与（deleted_at IS NULL）
- downgrade 显式 drop 四个原生枚举类型，保证「升级 -> 回退 -> 再升级」可循环
"""
from __future__ import annotations

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None

ENUMS = (
    ("ip_content_type", ("podcast_talk", "podcast_live", "lecture")),
    ("ip_project_status", ("draft", "processing", "failed", "review", "ready", "archived")),
    ("ip_consent_status", ("missing", "partial", "complete")),
    ("ip_upload_status", ("uploading", "uploaded", "failed")),
)


def upgrade() -> None:
    op.create_table(
        "ip_projects",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column(
            "content_type",
            sa.Enum(*ENUMS[0][1], name="ip_content_type"),
            nullable=False,
        ),
        sa.Column(
            "guest_names",
            postgresql.ARRAY(sa.Text()),
            server_default=sa.text("'{}'::text[]"),
            nullable=False,
        ),
        sa.Column("host_name", sa.Text(), nullable=True),
        sa.Column("recorded_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "status",
            sa.Enum(*ENUMS[1][1], name="ip_project_status"),
            server_default=sa.text("'draft'"),
            nullable=False,
        ),
        sa.Column(
            "consent_status",
            sa.Enum(*ENUMS[2][1], name="ip_consent_status"),
            server_default=sa.text("'missing'"),
            nullable=False,
        ),
        sa.Column("owner_id", sa.UUID(), nullable=False),
        sa.Column("org_id", sa.UUID(), nullable=False),
        sa.Column("site_id", sa.UUID(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("created_by", sa.UUID(), nullable=True),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_ip_projects_org_status", "ip_projects", ["org_id", "status"], unique=False)

    op.create_table(
        "ip_audio_files",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("project_id", sa.UUID(), nullable=False),
        sa.Column("storage_key", sa.Text(), nullable=False),
        sa.Column("original_filename", sa.Text(), nullable=True),
        sa.Column("mime_type", sa.String(length=128), nullable=True),
        sa.Column("size_bytes", sa.BigInteger(), nullable=True),
        sa.Column("duration_ms", sa.Integer(), nullable=True),
        sa.Column("sha256", sa.String(length=64), nullable=False),
        sa.Column("sample_rate", sa.Integer(), nullable=True),
        sa.Column("channels", sa.SmallInteger(), nullable=True),
        sa.Column(
            "upload_status",
            sa.Enum(*ENUMS[3][1], name="ip_upload_status"),
            server_default=sa.text("'uploading'"),
            nullable=False,
        ),
        sa.Column(
            "retention_until",
            sa.Date(),
            server_default=sa.text("(now() + interval '180 days')::date"),
            nullable=False,
        ),
        sa.Column("org_id", sa.UUID(), nullable=False),
        sa.Column("site_id", sa.UUID(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("created_by", sa.UUID(), nullable=True),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("char_length(sha256) = 64", name="ck_ip_audio_files_sha256_len"),
        sa.CheckConstraint(
            "duration_ms IS NULL OR duration_ms >= 0", name="ck_ip_audio_files_duration_nonneg"
        ),
        sa.CheckConstraint(
            "retention_until >= created_at::date", name="ck_ip_audio_files_retention_order"
        ),
        sa.CheckConstraint(
            "size_bytes IS NULL OR size_bytes >= 0", name="ck_ip_audio_files_size_nonneg"
        ),
        sa.ForeignKeyConstraint(["project_id"], ["ip_projects.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_ip_audio_files_project_id", "ip_audio_files", ["project_id"], unique=False)
    op.create_index(
        "uq_ip_audio_files_project_sha256_active",
        "ip_audio_files",
        ["project_id", "sha256"],
        unique=True,
        postgresql_where=sa.text("deleted_at IS NULL"),
    )


def downgrade() -> None:
    op.drop_index(
        "uq_ip_audio_files_project_sha256_active",
        table_name="ip_audio_files",
        postgresql_where=sa.text("deleted_at IS NULL"),
    )
    op.drop_index("ix_ip_audio_files_project_id", table_name="ip_audio_files")
    op.drop_table("ip_audio_files")
    op.drop_index("ix_ip_projects_org_status", table_name="ip_projects")
    op.drop_table("ip_projects")

    bind = op.get_bind()
    for name, values in reversed(ENUMS):
        sa.Enum(*values, name=name).drop(bind, checkfirst=True)
