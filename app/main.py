"""最小可运行 API：项目/音频文件写入与查询，用于集成方自测与本单证据演示。

本单交付核心是「模型 + 迁移 + schema」，接口只做薄层装配，业务规则不在此处膨胀。
"""
from __future__ import annotations

import uuid
from datetime import datetime, timezone

from fastapi import Depends, FastAPI, HTTPException, Query
from fastapi.responses import JSONResponse
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db import get_session
from app.models import IpAudioFile, IpProject
from app.schemas import (
    IpAudioFileCreate,
    IpAudioFileRead,
    IpProjectCreate,
    IpProjectRead,
)

app = FastAPI(title="IP 内容助手 · 数据表与迁移（S5-IP-001）", version="1.0.0")


@app.get("/healthz")
def healthz() -> dict:
    return {"ok": True}


@app.post("/api/ip/projects", response_model=IpProjectRead, status_code=201)
def create_project(payload: IpProjectCreate, db: Session = Depends(get_session)) -> IpProject:
    row = IpProject(**payload.model_dump())
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


@app.get("/api/ip/projects", response_model=list[IpProjectRead])
def list_projects(
    org_id: uuid.UUID = Query(...),
    status: str | None = Query(default=None),
    db: Session = Depends(get_session),
) -> list[IpProject]:
    stmt = select(IpProject).where(
        IpProject.org_id == org_id, IpProject.deleted_at.is_(None)
    )
    if status:
        stmt = stmt.where(IpProject.status == status)
    return list(db.scalars(stmt.order_by(IpProject.created_at.desc())))


@app.post(
    "/api/ip/projects/{project_id}/audio-files",
    response_model=IpAudioFileRead,
    status_code=201,
)
def create_audio_file(
    project_id: uuid.UUID, payload: IpAudioFileCreate, db: Session = Depends(get_session)
) -> IpAudioFile:
    project = db.get(IpProject, project_id)
    if project is None or project.deleted_at is not None:
        raise HTTPException(status_code=404, detail="PROJECT_NOT_FOUND")
    row = IpAudioFile(project_id=project_id, **payload.model_dump())
    db.add(row)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        if "uq_ip_audio_files_project_sha256_active" in str(exc.orig):
            return JSONResponse(  # type: ignore[return-value]
                status_code=409,
                content={"detail": "DUPLICATE_SHA256_IN_PROJECT"},
            )
        raise
    db.refresh(row)
    return row


@app.get("/api/ip/projects/{project_id}/audio-files", response_model=list[IpAudioFileRead])
def list_audio_files(
    project_id: uuid.UUID, include_deleted: bool = False, db: Session = Depends(get_session)
) -> list[IpAudioFile]:
    stmt = select(IpAudioFile).where(IpAudioFile.project_id == project_id)
    if not include_deleted:
        stmt = stmt.where(IpAudioFile.deleted_at.is_(None))
    return list(db.scalars(stmt.order_by(IpAudioFile.created_at)))


@app.delete("/api/ip/projects/{project_id}/audio-files/{file_id}", status_code=204)
def soft_delete_audio_file(
    project_id: uuid.UUID, file_id: uuid.UUID, db: Session = Depends(get_session)
) -> None:
    row = db.get(IpAudioFile, file_id)
    if row is None or row.project_id != project_id:
        raise HTTPException(status_code=404, detail="AUDIO_FILE_NOT_FOUND")
    row.deleted_at = datetime.now(timezone.utc)
    db.commit()
    return None
