from fastapi import APIRouter, HTTPException

from contracts import Citation, SourceChunk
from contracts.fixtures import load_b2
from engine.assess import find_citation

router = APIRouter()


@router.get("/source/{chunk_id}")
def source(chunk_id: str) -> SourceChunk:
    # Citations of the rules engine first, then the passages of the B2 demo answers.
    citation: Citation | None = find_citation(chunk_id) or load_b2().assess.citations.get(chunk_id)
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
