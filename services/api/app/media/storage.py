"""Private object storage for meal photos (MinIO in development, any S3 bucket in production).

Neutral object names (random UUIDs, no user names or dates); access only through short-lived signed URLs.
"""

import uuid
from typing import Any

import boto3
from botocore.client import Config
from botocore.exceptions import BotoCoreError, ClientError

from app.core.config import Settings, get_settings


class StorageService:
    def __init__(self, settings: Settings | None = None) -> None:
        self.s = settings or get_settings()

    def _client(self, endpoint: str | None = None) -> Any:
        return boto3.client(
            "s3",
            endpoint_url=endpoint or self.s.s3_endpoint,
            aws_access_key_id=self.s.s3_access_key,
            aws_secret_access_key=self.s.s3_secret_key,
            region_name=self.s.s3_region,
            config=Config(
                signature_version="s3v4",
                s3={"addressing_style": "path"},
                connect_timeout=3,
                read_timeout=5,
                retries={"max_attempts": 1},
            ),
        )

    @staticmethod
    def new_key(prefix: str = "meal-photos") -> str:
        return f"{prefix}/{uuid.uuid4().hex}.jpg"

    def upload_url(self, key: str, content_type: str = "image/jpeg") -> str:
        url: str = self._client(self.s.s3_public_endpoint).generate_presigned_url(
            "put_object",
            Params={"Bucket": self.s.s3_bucket, "Key": key, "ContentType": content_type},
            ExpiresIn=self.s.signed_url_seconds,
        )
        return url

    def download_url(self, key: str) -> str:
        url: str = self._client(self.s.s3_public_endpoint).generate_presigned_url(
            "get_object", Params={"Bucket": self.s.s3_bucket, "Key": key}, ExpiresIn=self.s.signed_url_seconds
        )
        return url

    def put_bytes(self, key: str, data: bytes, content_type: str = "image/jpeg") -> None:
        self._client().put_object(Bucket=self.s.s3_bucket, Key=key, Body=data, ContentType=content_type)

    def size(self, key: str) -> int | None:
        """The object's size in bytes, or None if it has not been uploaded."""
        try:
            head = self._client().head_object(Bucket=self.s.s3_bucket, Key=key)
        except ClientError:
            return None
        return int(head.get("ContentLength", 0))

    def get_bytes(self, key: str) -> bytes:
        data: bytes = self._client().get_object(Bucket=self.s.s3_bucket, Key=key)["Body"].read()
        return data

    def delete(self, key: str) -> None:
        self._client().delete_object(Bucket=self.s.s3_bucket, Key=key)

    def status(self) -> dict[str, Any]:
        """Bucket reachable and private (no public policy)."""
        try:
            c = self._client()
            c.head_bucket(Bucket=self.s.s3_bucket)
            try:
                c.get_bucket_policy(Bucket=self.s.s3_bucket)
                private = False
            except ClientError:
                private = True  # no bucket policy = no anonymous access
            return {"status": "up", "bucket": self.s.s3_bucket, "private": private}
        except (BotoCoreError, ClientError) as exc:
            return {"status": "down", "error": type(exc).__name__}
