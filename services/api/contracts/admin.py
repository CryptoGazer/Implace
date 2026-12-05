"""Sources, explainers and the update center (PLAN section 5A)."""

from datetime import datetime

from pydantic import BaseModel


class SourceChunk(BaseModel):
    id: str
    doc: str
    version: str
    date: str
    page: int | None = None
    section: str | None = None
    text: str


class ExplainerResult(BaseModel):
    text: str
    audio_url: str | None = None
    snapshot_id: str


class SourceInfo(BaseModel):
    id: str
    title: str
    version: str
    date: str
    last_checked_at: datetime | None = None
    badge: str | None = None


class CheckResult(BaseModel):
    changed: bool
    change_id: str | None = None


class ChangeDetail(BaseModel):
    id: str
    diff: dict
    summary: str
    impact: dict


class SnapshotRef(BaseModel):
    snapshot_id: str
