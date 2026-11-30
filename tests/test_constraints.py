"""AC3：同一 project 下重复 sha256 触发唯一约束；软删除记录不占位。"""
from __future__ import annotations

import uuid
from datetime import datetime, timezone

import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models import IpAudioFile, IpProject

SHA_A = "a" * 64
SHA_B = "b" * 64


def _project(session: Session) -> IpProject:
    p = IpProject(
        title="创始人播客 第 01 期（虚构）",
        content_type="podcast_talk",
        guest_names=["张三（虚构）"],
        host_name="李四（虚构）",
        owner_id=uuid.uuid4(),
        org_id=uuid.UUID("11111111-1111-1111-1111-111111111111"),
    )
    session.add(p)
    session.commit()
    return p


def _audio(project: IpProject, sha: str, storage_key: str) -> IpAudioFile:
    return IpAudioFile(
        project_id=project.id,
        org_id=project.org_id,
        storage_key=storage_key,
        original_filename="ep01-raw.wav",
        mime_type="audio/wav",
        size_bytes=10485760,
        duration_ms=1800000,
        sha256=sha,
        sample_rate=48000,
        channels=2,
    )


def test_ac3_duplicate_sha256_same_project_rejected(session: Session) -> None:
    project = _project(session)
    session.add(_audio(project, SHA_A, "org/ip/projects/%s/ep01.wav" % project.id))
    session.commit()

    session.add(_audio(project, SHA_A, "org/ip/projects/%s/ep01-copy.wav" % project.id))
    with pytest.raises(IntegrityError) as exc:
        session.commit()
    session.rollback()
    assert getattr(exc.value.orig, "sqlstate", None) == "23505", "必须是唯一约束冲突（23505）"
    assert "uq_ip_audio_files_project_sha256_active" in str(exc.value.orig)


def test_ac3_same_sha256_allowed_across_projects(session: Session) -> None:
    p1 = _project(session)
    p2 = _project(session)
    session.add(_audio(p1, SHA_A, "p1/ep01.wav"))
    session.add(_audio(p2, SHA_A, "p2/ep01.wav"))  # 不同项目同素材，允许
    session.commit()

    total = session.execute(text("SELECT count(*) FROM ip_audio_files WHERE sha256 = :s"), {"s": SHA_A})
    assert total.scalar_one() == 2


def test_ac3_soft_deleted_row_does_not_block_reupload(session: Session) -> None:
    project = _project(session)
    first = _audio(project, SHA_B, "p/ep02.wav")
    session.add(first)
    session.commit()

    # 软删除：记录保留，只打 deleted_at
    first.deleted_at = datetime.now(timezone.utc)
    session.commit()

    session.add(_audio(project, SHA_B, "p/ep02-reupload.wav"))
    session.commit()  # 不应报错：部分唯一索引只覆盖 deleted_at IS NULL

    rows = session.execute(
        text(
            "SELECT count(*) FROM ip_audio_files WHERE project_id = :p AND sha256 = :s "
            "AND deleted_at IS NULL"
        ),
        {"p": project.id, "s": SHA_B},
    ).scalar_one()
    assert rows == 1
    assert (
        session.execute(
            text("SELECT count(*) FROM ip_audio_files WHERE project_id = :p"), {"p": project.id}
        ).scalar_one()
        == 2
    )


def test_ac3_index_is_partial_unique(session: Session) -> None:
    row = session.execute(
        text(
            "SELECT indexdef FROM pg_indexes WHERE indexname = "
            "'uq_ip_audio_files_project_sha256_active'"
        )
    ).scalar_one()
    assert "UNIQUE" in row.upper()
    assert "deleted_at IS NULL" in row
