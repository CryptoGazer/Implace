from fastapi import APIRouter, HTTPException

from contracts import Citation, SourceChunk
from contracts.fixtures import load_b2
from engine.assess import find_citation
from kb import store

router = APIRouter()


@router.get("/source/{chunk_id}")
def source(chunk_id: str) -> SourceChunk:
    # Knowledge-base passages (D01@v2:p43:2) from the database; then citations of the rules
    # engine, then the passages of the B2 demo answers.
    if "@v" in chunk_id:
        try:
            chunk = store.run(lambda conn: store.get_chunk(conn, chunk_id))
        except store.KnowledgeBaseUnavailable as e:
            raise HTTPException(status_code=503, detail="Knowledge base unavailable") from e
        if chunk is None:
            raise HTTPException(status_code=404, detail="Unknown source chunk")
        return chunk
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
