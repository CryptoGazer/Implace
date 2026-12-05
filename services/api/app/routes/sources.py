from fastapi import APIRouter, HTTPException

from contracts import SourceChunk
from contracts.fixtures import load_b2

router = APIRouter()


@router.get("/source/{chunk_id}")
def source(chunk_id: str) -> SourceChunk:
    citation = load_b2().assess.citations.get(chunk_id)
    if citation is None:
        raise HTTPException(status_code=404, detail="Unknown source chunk")
    return SourceChunk(
        id=citation.id,
        doc=citation.doc,
        version=citation.version,
        date=citation.date,
        page=citation.page,
        section=citation.section,
        text=citation.quote,
    )
