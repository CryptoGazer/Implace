"""Sources, explainers and the update center (PLAN section 5A)."""

from datetime import datetime

from pydantic import BaseModel


class SourceChunk(BaseModel):
    """A passage of an official document: a search hit or the target of a citation link."""

    id: str
    doc: str
    title: str | None = None
    version: str
    date: str
    page: int | None = None
    section: str | None = None
    lang: str | None = None
    url: str | None = None
    text: str
    score: float | None = None  # hybrid-search score; None when the chunk is fetched by id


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
