"""AWS S3 object storage backend."""

from __future__ import annotations

from typing import Any

import boto3
from botocore.exceptions import BotoCoreError, ClientError

from app.config import settings
from app.utils.errors import ServiceUnavailableError
from app.utils.logger import get_logger

logger = get_logger(__name__)


class S3StorageBackend:
    def __init__(self) -> None:
        if not settings.s3_bucket_name:
            raise ServiceUnavailableError("S3_BUCKET_NAME is not configured")
        self._bucket = settings.s3_bucket_name
        self._client: Any | None = None

    def _get_client(self) -> Any:
        if self._client is None:
            self._client = boto3.client(
                "s3",
                region_name=settings.aws_region,
                aws_access_key_id=settings.aws_access_key_id,
                aws_secret_access_key=settings.aws_secret_access_key,
            )
        return self._client

    def save(self, key: str, data: bytes, content_type: str) -> str:
        try:
            self._get_client().put_object(
                Bucket=self._bucket,
                Key=key,
                Body=data,
                ContentType=content_type,
                ServerSideEncryption="AES256",
            )
        except (BotoCoreError, ClientError) as exc:
            logger.error("s3_upload_failed", key=key, error=str(exc))
            raise ServiceUnavailableError("File storage is temporarily unavailable") from exc
        return f"s3://{self._bucket}/{key}"

    def load(self, key: str) -> bytes:
        try:
            response = self._get_client().get_object(Bucket=self._bucket, Key=key)
            return response["Body"].read()
        except (BotoCoreError, ClientError) as exc:
            logger.error("s3_download_failed", key=key, error=str(exc))
            raise ServiceUnavailableError("Stored file could not be retrieved") from exc

    def delete(self, key: str) -> None:
        try:
            self._get_client().delete_object(Bucket=self._bucket, Key=key)
        except (BotoCoreError, ClientError) as exc:
            # Deletion is best-effort during retention cleanup.
            logger.warning("s3_delete_failed", key=key, error=str(exc))

    def presigned_url(self, key: str, expires_in: int = 300) -> str:
        return self._get_client().generate_presigned_url(
            "get_object",
            Params={"Bucket": self._bucket, "Key": key},
            ExpiresIn=expires_in,
        )
