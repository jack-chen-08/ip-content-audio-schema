"""Pydantic 读写 schema（v2）。

枚举写死为 Literal，保证「枚举外的值」在应用层先被拒，数据库层再由原生枚举兜底。
sha256 统一小写十六进制 64 位。
"""
from __future__ import annotations

import re
import uuid
from datetime import date, datetime, timedelta, timezone
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

ContentType = Literal["podcast_talk", "podcast_live", "lecture"]
ProjectStatus = Literal["draft", "processing", "failed", "review", "ready", "archived"]
ConsentStatus = Literal["missing", "partial", "complete"]
UploadStatus = Literal["uploading", "uploaded", "failed"]

_SHA256_RE = re.compile(r"^[0-9a-f]{64}$")


class _Base(BaseModel):
    model_config = ConfigDict(extra="forbid", from_attributes=True)


class IpProjectCreate(_Base):
    org_id: uuid.UUID
    site_id: uuid.UUID | None = None
    title: str = Field(min_length=1, max_length=200)
    content_type: ContentType
    guest_names: list[str] = Field(default_factory=list, max_length=20)
    host_name: str | None = Field(default=None, max_length=100)
    recorded_at: datetime | None = None
    status: ProjectStatus = "draft"
    consent_status: ConsentStatus = "missing"
    owner_id: uuid.UUID
    created_by: uuid.UUID | None = None

    @field_validator("guest_names")
    @classmethod
    def _no_blank_guest(cls, v: list[str]) -> list[str]:
        if any(not g or not g.strip() for g in v):
            raise ValueError("guest_names 不允许空字符串")
        return [g.strip() for g in v]


class IpProjectUpdate(_Base):
    title: str | None = Field(default=None, min_length=1, max_length=200)
    status: ProjectStatus | None = None
    consent_status: ConsentStatus | None = None
    host_name: str | None = Field(default=None, max_length=100)
    guest_names: list[str] | None = None


class IpProjectRead(_Base):
    id: uuid.UUID
    org_id: uuid.UUID
    site_id: uuid.UUID | None
    title: str
    content_type: ContentType
    guest_names: list[str]
    host_name: str | None
    recorded_at: datetime | None
    status: ProjectStatus
    consent_status: ConsentStatus
    owner_id: uuid.UUID
    created_at: datetime
    updated_at: datetime
    deleted_at: datetime | None


class IpAudioFileCreate(_Base):
    org_id: uuid.UUID
    site_id: uuid.UUID | None = None
    storage_key: str = Field(min_length=1, max_length=512)
    original_filename: str | None = Field(default=None, max_length=255)
    mime_type: str | None = Field(default=None, max_length=128)
    size_bytes: int | None = Field(default=None, ge=0)
    duration_ms: int | None = Field(default=None, ge=0)
    sha256: str
    sample_rate: int | None = Field(default=None, ge=8000, le=192000)
    channels: int | None = Field(default=None, ge=1, le=8)
    upload_status: UploadStatus = "uploading"
    retention_until: date | None = None
    created_by: uuid.UUID | None = None

    @field_validator("sha256")
    @classmethod
    def _sha_lower(cls, v: str) -> str:
        v2 = v.strip().lower()
        if not _SHA256_RE.match(v2):
            raise ValueError("sha256 必须是小写十六进制 64 位")
        return v2

    @model_validator(mode="after")
    def _default_retention(self) -> "IpAudioFileCreate":
        """默认上传后 180 天；若显式给出更短期限（授权缩短）则保留客户给定值。"""
        if self.retention_until is None:
            self.retention_until = (datetime.now(timezone.utc) + timedelta(days=180)).date()
        return self


class IpAudioFileRead(_Base):
    id: uuid.UUID
    org_id: uuid.UUID
    site_id: uuid.UUID | None
    project_id: uuid.UUID
    storage_key: str
    original_filename: str | None
    mime_type: str | None
    size_bytes: int | None
    duration_ms: int | None
    sha256: str
    sample_rate: int | None
    channels: int | None
    upload_status: UploadStatus
    retention_until: date
    created_at: datetime
    updated_at: datetime
    deleted_at: datetime | None
