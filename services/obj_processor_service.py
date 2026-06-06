import logging
import re

import requests
from fastapi import HTTPException

from services.config import require_env

logger = logging.getLogger(__name__)


class ObjProcessorService:
    def __init__(self) -> None:
        self.processor_url = require_env("OBJ_PROCESSOR_URL")
        logger.info("Initializing obj processor service: processor_url=%s", self.processor_url)

    def process_zip(self, zip_url: str) -> tuple[str | None, bytes]:
        logger.info("Sending zip to obj processor")
        try:
            response = requests.post(
                f"{self.processor_url}/api/images-to-obj",
                json={"zip_url": zip_url},
                timeout=900,
            )
        except requests.RequestException as exc:
            logger.exception("Obj processor request failed")
            raise HTTPException(status_code=502, detail=f"Processor service request failed: {exc}") from exc

        if not response.ok:
            logger.warning("Obj processor failed: status=%s body=%s", response.status_code, response.text[:500])
            raise HTTPException(
                status_code=502,
                detail=f"Processor service failed with status {response.status_code}: {response.text[:500]}",
            )

        if not response.content:
            logger.warning("Obj processor returned empty response")
            raise HTTPException(status_code=502, detail="Processor service returned an empty .obj file")

        filename = self._response_filename(response.headers.get("Content-Disposition"))
        logger.info("Obj processor succeeded: filename=%s size_bytes=%s", filename, len(response.content))
        return filename, response.content

    @staticmethod
    def _response_filename(content_disposition: str | None) -> str | None:
        if not content_disposition:
            return None

        match = re.search(r'filename="?([^";]+)"?', content_disposition)
        if not match:
            return None

        filename = match.group(1).strip()
        if not filename.lower().endswith(".obj"):
            return None

        return filename
