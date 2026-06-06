import io
import logging
import zipfile
from pathlib import PurePosixPath

from fastapi import HTTPException

from services.gcs_service import GCSService
from services.obj_processor_service import ObjProcessorService

logger = logging.getLogger(__name__)


class PhotoZipService:
    def __init__(
        self,
        storage_service: GCSService | None = None,
        obj_processor_service: ObjProcessorService | None = None,
    ) -> None:
        self.storage_service = storage_service or GCSService()
        self.obj_processor_service = obj_processor_service

    def upload_zip(self, file_bytes: bytes, original_filename: str) -> dict:
        logger.info("Validating zip archive: filename=%s size_bytes=%s", original_filename, len(file_bytes))
        try:
            zipfile.ZipFile(io.BytesIO(file_bytes))
        except zipfile.BadZipFile as exc:
            logger.warning("Invalid zip archive: filename=%s", original_filename)
            raise HTTPException(status_code=400, detail="Uploaded file is not a valid zip archive") from exc

        zip_filename = self._safe_zip_name(original_filename)
        zip_object_key = f"zips/{zip_filename}"
        logger.info("Uploading zip archive: filename=%s key=%s", zip_filename, zip_object_key)
        self.storage_service.upload_object(zip_object_key, file_bytes, "application/zip")
        logger.info("Zip archive uploaded: filename=%s key=%s", zip_filename, zip_object_key)

        return {
            "message": "Zip uploaded successfully",
            "bucket": self.storage_service.bucket_name,
            "zip_file": {"filename": zip_filename, "key": zip_object_key},
        }

    def process_zip(self, file_bytes: bytes, original_filename: str) -> tuple[str, bytes]:
        logger.info("Processing zip archive: filename=%s", original_filename)
        upload_result = self.upload_zip(file_bytes, original_filename)
        zip_object_key = upload_result["zip_file"]["key"]
        zip_url = self.storage_service.signed_download_url(zip_object_key)
        logger.info("Calling obj processor for zip: key=%s", zip_object_key)
        obj_processor_service = self.obj_processor_service or ObjProcessorService()
        processor_filename, obj_bytes = obj_processor_service.process_zip(zip_url)
        zip_filename = self._safe_zip_name(original_filename)
        obj_filename = self._safe_obj_name(processor_filename) if processor_filename else f"{zip_filename[:-4]}.obj"
        logger.info("Zip processing finished: zip_filename=%s obj_filename=%s obj_size_bytes=%s", zip_filename, obj_filename, len(obj_bytes))
        return obj_filename, obj_bytes

    @staticmethod
    def _safe_zip_name(name: str) -> str:
        candidate = PurePosixPath(name).name
        if not candidate or candidate in {".", ".."} or not candidate.lower().endswith(".zip"):
            raise HTTPException(status_code=400, detail="Invalid zip file name")
        return candidate

    @staticmethod
    def _safe_obj_name(name: str) -> str:
        candidate = PurePosixPath(name).name
        if not candidate or candidate in {".", ".."} or not candidate.lower().endswith(".obj"):
            raise HTTPException(status_code=502, detail="Processor service returned an invalid .obj filename")
        return candidate
