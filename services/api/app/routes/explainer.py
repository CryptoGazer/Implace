from fastapi import APIRouter

from contracts import ExplainerResult, Lang, VaccineId
from contracts.fixtures import MOCK_SNAPSHOT_ID

router = APIRouter()


@router.get("/explainer/{vaccine}")
def explainer(vaccine: VaccineId, lang: Lang = Lang.DE) -> ExplainerResult:
    return ExplainerResult(
        text=f"[mock] {vaccine.value} ({lang.value})", snapshot_id=MOCK_SNAPSHOT_ID
    )
