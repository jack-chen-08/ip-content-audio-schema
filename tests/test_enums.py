"""AC4：status / consent_status 写入枚举外的值被拒绝（数据库层 + 应用层两道）。"""
from __future__ import annotations

import uuid

import pytest
from pydantic import ValidationError
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session

from app.schemas import IpProjectCreate

ORG = "22222222-2222-2222-2222-222222222222"


def _insert_project_raw(session: Session, status: str, consent: str) -> None:
    session.execute(
        text(
            "INSERT INTO ip_projects (id, title, content_type, guest_names, status, consent_status,"
            " owner_id, org_id) VALUES (:id, :t, :ct, '{}'::text[], :st, :cs, :ow, :org)"
        ),
        {
            "id": str(uuid.uuid4()),
            "t": "越界枚举探测（虚构）",
            "ct": "lecture",
            "st": status,
            "cs": consent,
            "ow": str(uuid.uuid4()),
            "org": ORG,
        },
    )


def test_ac4_db_rejects_invalid_status(session: Session) -> None:
    with pytest.raises(DBAPIError) as exc:
        _insert_project_raw(session, "published", "missing")
    session.rollback()
    assert getattr(exc.value.orig, "sqlstate", None) == "22P02", "非法枚举值必须是 22P02 类型错误"


def test_ac4_db_rejects_invalid_consent_status(session: Session) -> None:
    with pytest.raises(DBAPIError) as exc:
        _insert_project_raw(session, "draft", "signed")
    session.rollback()
    assert getattr(exc.value.orig, "sqlstate", None) == "22P02"


def test_ac4_db_rejects_invalid_content_type(session: Session) -> None:
    """content_type 也是原生枚举：库层必须拒绝未定义取值，不能只靠应用层校验。"""
    with pytest.raises(DBAPIError) as exc:
        session.execute(
            text(
                "INSERT INTO ip_projects (id, title, content_type, guest_names, status, consent_status,"
                " owner_id, org_id) VALUES (:id, :t, :ct, '{}'::text[], 'draft', 'missing', :ow, :org)"
            ),
            {
                "id": str(uuid.uuid4()),
                "t": "内容类型越界探测（虚构）",
                "ct": "webinar",
                "ow": str(uuid.uuid4()),
                "org": ORG,
            },
        )
    session.rollback()
    assert getattr(exc.value.orig, "sqlstate", None) == "22P02"


def test_ac4_all_enum_values_accepted(session: Session) -> None:
    """正向对照：合法值必须都能写进去，否则上面的「被拒绝」说明不了问题。"""
    cases = [
        ("draft", "missing"),
        ("processing", "partial"),
        ("failed", "complete"),
        ("review", "complete"),
        ("ready", "complete"),
        ("archived", "missing"),
    ]
    for st, cs in cases:
        _insert_project_raw(session, st, cs)
        session.commit()
    assert (
        session.execute(text("SELECT count(*) FROM ip_projects WHERE org_id = :o"), {"o": ORG})
        .scalar_one()
        == len(cases)
    )


@pytest.mark.parametrize(
    "payload",
    [
        {"status": "published"},
        {"consent_status": "signed"},
        {"content_type": "webinar"},
    ],
)
def test_ac4_schema_rejects_invalid_enum(payload: dict) -> None:
    base = {
        "org_id": ORG,
        "title": "边界值探测（虚构）",
        "content_type": "podcast_live",
        "owner_id": "33333333-3333-3333-3333-333333333333",
        "status": "draft",
        "consent_status": "missing",
    }
    base.update(payload)
    with pytest.raises(ValidationError):
        IpProjectCreate(**base)


def test_ac4_schema_accepts_valid_enum() -> None:
    obj = IpProjectCreate(
        org_id=ORG,
        title="合法值（虚构）",
        content_type="podcast_talk",
        owner_id="44444444-4444-4444-4444-444444444444",
        status="review",
        consent_status="partial",
    )
    assert obj.status == "review" and obj.consent_status == "partial"
