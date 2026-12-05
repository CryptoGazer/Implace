"""Mock data for booklet B2 (fictional patient from the GSK pack), validated by the contract."""

import json
from functools import cache
from pathlib import Path

from pydantic import BaseModel

from contracts.assess import AssessRequest, AssessResult
from contracts.questions import AskResult, ParsedQuestion

_B2_DIR = Path(__file__).parent / "mocks" / "b2"
MOCK_SNAPSHOT_ID = "mock-b2"


class B2Fixture(BaseModel):
    request: AssessRequest
    assess: AssessResult
    parsed: ParsedQuestion
    ask: AskResult


def _read(name: str) -> dict:
    return json.loads((_B2_DIR / name).read_text(encoding="utf-8"))


@cache
def load_b2() -> B2Fixture:
    """Load and validate the B2 mock; a contract drift fails here, not in the UI."""
    ask = _read("ask.json")
    return B2Fixture(
        request=_read("request.json"),
        assess=_read("assess.json"),
        parsed=ask["parsed"],
        ask=ask["answer"],
    )
