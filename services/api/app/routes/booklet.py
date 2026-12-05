from fastapi import APIRouter, UploadFile

from contracts import ExtractResult, seams

router = APIRouter()


@router.post("/booklet/extract")
async def extract(images: list[UploadFile]) -> ExtractResult:
    # Photos stay in memory and are never written to disk.
    data = [await image.read() for image in images]
    return seams.extract_booklet(data)
