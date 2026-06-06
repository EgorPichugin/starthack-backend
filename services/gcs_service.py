from datetime import timedelta
import json
import logging
import os

from google.oauth2 import service_account
from google.cloud import storage

from services.config import require_env

logger = logging.getLogger(__name__)


class GCSService:
    def __init__(self) -> None:
        self.bucket_name = require_env("GOOGLE_CLOUD_STORAGE_BUCKET_NAME")
        project_id = require_env("GOOGLE_CLOUD_PROJECT_ID")
        logger.info("Initializing GCS service: project_id=%s bucket=%s", project_id, self.bucket_name)
        self.client = storage.Client(
            project=project_id,
            credentials=self._credentials_from_env(),
        )
        self.bucket = self.client.bucket(self.bucket_name)

    @staticmethod
    def _credentials_from_env() -> service_account.Credentials | None:
        credentials_json = os.getenv("GOOGLE_APPLICATION_CREDENTIALS_JSON")
        if not credentials_json:
            logger.info("Using Google credentials from GOOGLE_APPLICATION_CREDENTIALS or default environment")
            return None

        try:
            credentials_info = json.loads(credentials_json)
        except json.JSONDecodeError as exc:
            raise RuntimeError("GOOGLE_APPLICATION_CREDENTIALS_JSON is not valid JSON") from exc

        logger.info("Using Google credentials from GOOGLE_APPLICATION_CREDENTIALS_JSON")
        return service_account.Credentials.from_service_account_info(credentials_info)

    def upload_object(self, key: str, payload: bytes, content_type: str) -> None:
        logger.info("Uploading object to GCS: bucket=%s key=%s size_bytes=%s content_type=%s", self.bucket_name, key, len(payload), content_type)
        blob = self.bucket.blob(key)
        blob.upload_from_string(payload, content_type=content_type)
        logger.info("Uploaded object to GCS: bucket=%s key=%s", self.bucket_name, key)

    def signed_download_url(self, key: str, expiration_minutes: int = 60) -> str:
        logger.info("Generating signed download URL: bucket=%s key=%s expiration_minutes=%s", self.bucket_name, key, expiration_minutes)
        blob = self.bucket.blob(key)
        return blob.generate_signed_url(
            version="v4",
            expiration=timedelta(minutes=expiration_minutes),
            method="GET",
        )

    def delete_objects(self, prefix: str | None = None) -> int:
        logger.info("Deleting GCS objects: bucket=%s prefix=%s", self.bucket_name, prefix)
        deleted_count = 0
        blobs = self.client.list_blobs(self.bucket_name, prefix=prefix)

        for blob in blobs:
            logger.info("Deleting GCS object: bucket=%s key=%s", self.bucket_name, blob.name)
            blob.delete()
            deleted_count += 1

        logger.info("Deleted GCS objects: bucket=%s prefix=%s deleted_count=%s", self.bucket_name, prefix, deleted_count)
        return deleted_count
