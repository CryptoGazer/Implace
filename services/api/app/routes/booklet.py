from fastapi import APIRouter, HTTPException, UploadFile
from fastapi.concurrency import run_in_threadpool
from starlette.formparsers import MultiPartParser

from app.settings import as_of
from contracts import BookletTextRequest, ExtractResult, seams
from contracts.fixtures import MOCK_SNAPSHOT_ID, load_b2

router = APIRouter()

# Photos stay in memory and are never written to disk. Starlette spools an upload to a
# temporary file past 1 MiB, and a phone photo is larger, so raise that limit above the
# biggest photo we accept; anything bigger is refused.
MAX_IMAGE_BYTES = 20 * 1024 * 1024
MultiPartParser.spool_max_size = MAX_IMAGE_BYTES + 1024 * 1024


@router.post("/booklet/extract")
async def extract(images: list[UploadFile]) -> ExtractResult:
    data = [await image.read() for image in images]
    if any(len(d) > MAX_IMAGE_BYTES for d in data):
        raise HTTPException(status_code=413, detail="Photo larger than 20 MB")
    # The reader calls the VLM synchronously (seconds); keep the event loop free.
    result = await run_in_threadpool(seams.extract_booklet, data)
    if result.snapshot_id == MOCK_SNAPSHOT_ID:
        # The mock answers booklet B2 for any photo: that must never look like a reading.
        raise HTTPException(status_code=503, detail="Booklet reader not connected")
    return result


@router.post("/booklet/text")
async def from_text(req: BookletTextRequest) -> ExtractResult:
    """The vaccinations typed from the booklet when its photos were not (fully) read."""
    result = await run_in_threadpool(seams.extract_booklet_text, req.text, req.lang, as_of())
    if result.snapshot_id == MOCK_SNAPSHOT_ID:
        raise HTTPException(status_code=503, detail="Booklet reader not connected")
    return result


@router.get("/booklet/demo")
def demo() -> ExtractResult:
    """Booklet B2 for the demo button: shown as a demo, never as the reading of a photo."""
    b2 = load_b2().request
    return ExtractResult(
        entries=b2.records, birth_date=b2.profile.birth_date, snapshot_id=MOCK_SNAPSHOT_ID
    )
