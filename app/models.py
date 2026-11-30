"""S5-IP-001 个人 IP 内容项目与音频文件表 models.

统一技术约定：业务表含 id / org_id / site_id / created_at / created_by / updated_at / deleted_at。
金额一律以「分」存整数（本单两表无金额字段）。
枚举一律用 PostgreSQL 原生枚举，避免脏值落库。
"""
from __future__ import annotations

import uuid
from datetime import date, datetime

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    Date,
    DateTime,
    Enum,
    ForeignKey,
    Index,
    Integer,
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import ARRAY, UUID
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

CONTENT_TYPE = ("podcast_talk", "podcast_live", "lecture")
PROJECT_STATUS = ("draft", "processing", "failed", "review", "ready", "archived")
CONSENT_STATUS = ("missing", "partial", "complete")
UPLOAD_STATUS = ("uploading", "uploaded", "failed")

DEFAULT_RETENTION_DAYS = 180


class Base(DeclarativeBase):
    pass


def _uuid_pk() -> Mapped[uuid.UUID]:
    return mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)


class AuditMixin:
    """统一业务列。created_by 为操作人（S2-IAM 提供，本仓用 UUID 桩）。"""

    org_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    site_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    created_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class IpProject(Base, AuditMixin):
    """内容项目：一期一份创始人播客或一场讲座对应一条。"""

    __tablename__ = "ip_projects"

    id: Mapped[uuid.UUID] = _uuid_pk()
    title: Mapped[str] = mapped_column(Text, nullable=False)
    content_type: Mapped[str] = mapped_column(
        Enum(*CONTENT_TYPE, name="ip_content_type", values_callable=lambda e: list(e)),
        nullable=False,
    )
    guest_names: Mapped[list[str]] = mapped_column(
        ARRAY(Text), nullable=False, server_default=text("'{}'::text[]")
    )
    host_name: Mapped[str | None] = mapped_column(Text, nullable=True)
    recorded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    status: Mapped[str] = mapped_column(
        Enum(*PROJECT_STATUS, name="ip_project_status", values_callable=lambda e: list(e)),
        nullable=False,
        server_default=text("'draft'"),
    )
    consent_status: Mapped[str] = mapped_column(
        Enum(*CONSENT_STATUS, name="ip_consent_status", values_callable=lambda e: list(e)),
        nullable=False,
        server_default=text("'missing'"),
    )
    owner_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)

    audio_files: Mapped[list["IpAudioFile"]] = relationship(
        back_populates="project", cascade="all, delete-orphan", passive_deletes=True
    )

    __table_args__ = (
        Index("ix_ip_projects_org_status", "org_id", "status"),
    )


class IpAudioFile(Base, AuditMixin):
    """音频文件：同一 project 内 sha256 唯一（软删除记录除外）。"""

    __tablename__ = "ip_audio_files"

    id: Mapped[uuid.UUID] = _uuid_pk()
    project_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("ip_projects.id", ondelete="CASCADE"),
        nullable=False,
    )
    storage_key: Mapped[str] = mapped_column(Text, nullable=False)
    original_filename: Mapped[str | None] = mapped_column(Text, nullable=True)
    mime_type: Mapped[str | None] = mapped_column(String(128), nullable=True)
    size_bytes: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    duration_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    sample_rate: Mapped[int | None] = mapped_column(Integer, nullable=True)
    channels: Mapped[int | None] = mapped_column(SmallInteger, nullable=True)
    upload_status: Mapped[str] = mapped_column(
        Enum(*UPLOAD_STATUS, name="ip_upload_status", values_callable=lambda e: list(e)),
        nullable=False,
        server_default=text("'uploading'"),
    )
    retention_until: Mapped[date] = mapped_column(
        Date,
        nullable=False,
        server_default=text("(now() + interval '%d days')::date" % DEFAULT_RETENTION_DAYS),
    )

    project: Mapped[IpProject] = relationship(back_populates="audio_files")

    __table_args__ = (
        Index(
            "uq_ip_audio_files_project_sha256_active",
            "project_id",
            "sha256",
            unique=True,
            postgresql_where=text("deleted_at IS NULL"),
        ),
        Index("ix_ip_audio_files_project_id", "project_id"),
        CheckConstraint("char_length(sha256) = 64", name="ck_ip_audio_files_sha256_len"),
        CheckConstraint("size_bytes IS NULL OR size_bytes >= 0", name="ck_ip_audio_files_size_nonneg"),
        CheckConstraint("duration_ms IS NULL OR duration_ms >= 0", name="ck_ip_audio_files_duration_nonneg"),
        CheckConstraint(
            "retention_until >= created_at::date", name="ck_ip_audio_files_retention_order"
        ),
    )
