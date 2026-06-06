import asyncio
import os
import logging
import time
from pathlib import Path

import uvicorn
from fastapi import Request
from fastapi import FastAPI, File, HTTPException, Query, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse

from services.gcs_service import GCSService
from services.logging_config import setup_logging
from services.photo_zip_service import PhotoZipService

setup_logging()
logger = logging.getLogger(__name__)

app = FastAPI(title="Photo Zip Upload Service", version="1.0.0")
OBJ_OUTPUT_DIR = Path(os.getenv("OBJ_OUTPUT_DIR", "/tmp/f"))
processing_lock = asyncio.Lock()

app.add_middleware(
    CORSMiddleware,
    allow_origins=os.getenv("CORS_ORIGINS", "*").split(","),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def log_requests(request: Request, call_next):
    start_time = time.perf_counter()
    logger.info("Request started: %s %s", request.method, request.url.path)

    try:
        response = await call_next(request)
    except Exception:
        logger.exception("Request failed: %s %s", request.method, request.url.path)
        raise

    duration_ms = (time.perf_counter() - start_time) * 1000
    logger.info(
        "Request finished: %s %s status=%s duration_ms=%.2f",
        request.method,
        request.url.path,
        response.status_code,
        duration_ms,
    )
    return response


@app.get("/health")
def health_check() -> dict:
    logger.info("Health check requested")
    return {"status": "ok"}


@app.post("/upload-zip")
async def upload_zip(zip_file: UploadFile = File(...)) -> dict:
    filename = zip_file.filename or ""
    logger.info("Upload zip requested: filename=%s", filename)
    if not filename.lower().endswith(".zip"):
        logger.warning("Upload zip rejected: invalid extension filename=%s", filename)
        raise HTTPException(status_code=400, detail="Please upload a .zip file")

    file_bytes = await zip_file.read()
    if not file_bytes:
        logger.warning("Upload zip rejected: empty file filename=%s", filename)
        raise HTTPException(status_code=400, detail="Uploaded file is empty")

    logger.info("Upload zip accepted: filename=%s size_bytes=%s", filename, len(file_bytes))
    return PhotoZipService().upload_zip(file_bytes, filename)


@app.post("/process-zip")
async def process_zip(file: UploadFile = File(...)) -> dict:
    if processing_lock.locked():
        logger.warning("Process zip rejected: another process is already running")
        raise HTTPException(
            status_code=409,
            detail="Please wait until the current process finishes and try again",
        )

    filename = file.filename or ""
    logger.info("Process zip requested: filename=%s", filename)
    if not filename.lower().endswith(".zip"):
        logger.warning("Process zip rejected: invalid extension filename=%s", filename)
        raise HTTPException(status_code=400, detail="Please upload a .zip file")

    file_bytes = await file.read()
    if not file_bytes:
        logger.warning("Process zip rejected: empty file filename=%s", filename)
        raise HTTPException(status_code=400, detail="Uploaded file is empty")

    async with processing_lock:
        logger.info("Process zip started: filename=%s size_bytes=%s", filename, len(file_bytes))
        obj_filename, obj_bytes = PhotoZipService().process_zip(file_bytes, filename)
        OBJ_OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
        obj_path = OBJ_OUTPUT_DIR / obj_filename
        obj_path.write_bytes(obj_bytes)
        logger.info("Obj file saved: path=%s size_bytes=%s", obj_path, len(obj_bytes))

        return {
            "message": "Obj file processed and saved successfully",
            "filename": obj_filename,
            "path": str(obj_path),
            "download_url": f"/obj-files/{obj_filename}",
            "size_bytes": len(obj_bytes),
        }


@app.get("/obj-files/{filename}")
def download_obj_file(filename: str) -> FileResponse:
    logger.info("Obj file download requested: filename=%s", filename)
    if "/" in filename or "\\" in filename or not filename.lower().endswith(".obj"):
        logger.warning("Obj file download rejected: invalid filename=%s", filename)
        raise HTTPException(status_code=400, detail="Invalid .obj filename")

    obj_path = OBJ_OUTPUT_DIR / filename
    if not obj_path.is_file():
        logger.warning("Obj file download rejected: file not found filename=%s", filename)
        raise HTTPException(status_code=404, detail="Obj file not found")

    logger.info("Obj file download started: path=%s", obj_path)
    return FileResponse(
        obj_path,
        media_type="text/plain",
        filename=filename,
    )


@app.delete("/clean-bucket")
def clean_bucket(
    confirm: bool = Query(False),
    prefix: str | None = Query(None),
) -> dict:
    logger.info("Clean bucket requested: confirm=%s prefix=%s", confirm, prefix)
    if not confirm:
        logger.warning("Clean bucket rejected: missing confirm=true")
        raise HTTPException(status_code=400, detail="Set confirm=true to clean the bucket")

    storage_service = GCSService()
    deleted_count = storage_service.delete_objects(prefix)
    logger.info("Clean bucket finished: bucket=%s prefix=%s deleted_count=%s", storage_service.bucket_name, prefix, deleted_count)
    return {
        "message": "Bucket cleaned successfully",
        "bucket": storage_service.bucket_name,
        "prefix": prefix,
        "deleted_count": deleted_count,
    }


if __name__ == "__main__":
    uvicorn.run(
        "main:app",
        host=os.getenv("HOST", "127.0.0.1"),
        port=int(os.getenv("PORT", "8000")),
        reload=os.getenv("RELOAD", "true").lower() == "true",
    )
