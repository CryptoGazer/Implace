from fastapi import APIRouter, UploadFile
from fastapi.concurrency import run_in_threadpool

from contracts import ExtractResult, seams

router = APIRouter()


@router.post("/booklet/extract")
async def extract(images: list[UploadFile]) -> ExtractResult:
    # Photos stay in memory and are never written to disk.
    data = [await image.read() for image in images]
    # The reader calls the VLM synchronously (seconds); keep the event loop free.
    return await run_in_threadpool(seams.extract_booklet, data)
