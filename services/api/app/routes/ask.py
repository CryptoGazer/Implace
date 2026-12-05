from datetime import date

from fastapi import APIRouter

from contracts import AskRequest, AskResult, seams

router = APIRouter()


@router.post("/ask")
def ask(req: AskRequest) -> AskResult:
    parsed = seams.parse_question(req.question, req.lang)
    chunks = seams.search_kb(req.question, parsed.q_de, date.today(), parsed.vaccines)
    return seams.answer_rag(req.question, req.lang, chunks)
