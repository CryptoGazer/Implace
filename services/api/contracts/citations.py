"""Verbatim source passages that back every answer."""

from pydantic import BaseModel


class Citation(BaseModel):
    """An exact passage: document, version, date, location and the quote itself."""

    id: str
    doc: str
    title: str | None = None
    version: str
    date: str
    page: int | None = None
    section: str | None = None
    quote: str
    url: str | None = None
