from fastapi import APIRouter

from app.settings import as_of
from contracts import AskRequest, AskResult, seams

router = APIRouter()


@router.post("/ask")
def ask(req: AskRequest) -> AskResult:
    parsed = seams.parse_question(req.question, req.lang)
    chunks = seams.search_kb(req.question, parsed.q_de, as_of(), parsed.vaccines)
    return seams.answer_rag(req.question, req.lang, chunks)
