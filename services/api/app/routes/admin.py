"""Update center endpoints (PLAN 5A). Mocks until the updater exists."""

from fastapi import APIRouter

from contracts import ChangeDetail, CheckResult, SnapshotRef, SourceInfo
from contracts.fixtures import MOCK_SNAPSHOT_ID

router = APIRouter(prefix="/admin")

_SOURCES = [
    SourceInfo(
        id="D01",
        title="Schweizerischer Impfplan 2026",
        version="Stand Februar 2026",
        date="2026-02",
    ),
    SourceInfo(
        id="D02",
        title="Referenzdokument Prophylaktische Impfungen (KLV Art. 12a)",
        version="01.01.2027",
        date="2027-01-01",
    ),
    SourceInfo(
        id="T01", title="Cantonal table", version="Freeze date 02.12.2026", date="2026-12-02"
    ),
]


@router.get("/sources")
def sources() -> list[SourceInfo]:
    return _SOURCES


@router.post("/sources/{source_id}/check")
def check(source_id: str) -> CheckResult:
    return CheckResult(changed=False)


@router.post("/versions")
def upload_version() -> CheckResult:
    return CheckResult(changed=True, change_id="mock-change")


@router.get("/changes/{change_id}")
def change(change_id: str) -> ChangeDetail:
    return ChangeDetail(
        id=change_id, diff={}, summary="[mock]", impact={"rule_ids": [], "tests": []}
    )


@router.post("/changes/{change_id}/approve")
def approve(change_id: str) -> SnapshotRef:
    return SnapshotRef(snapshot_id=MOCK_SNAPSHOT_ID)


@router.post("/snapshots/{snapshot_id}/activate")
def activate(snapshot_id: str) -> SnapshotRef:
    return SnapshotRef(snapshot_id=snapshot_id)
