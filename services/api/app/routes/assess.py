from fastapi import APIRouter

from contracts import AssessRequest, AssessResult, seams

router = APIRouter()


@router.post("/assess")
def assess(req: AssessRequest) -> AssessResult:
    return seams.assess(req.profile, req.records, req.as_of, req.pharmacy_canton, facts=req.facts)
