"""Where attachments are kept: memory, a local directory, or an S3-compatible bucket."""

from pathlib import Path
from typing import Literal, Self

from pydantic import Field, SecretStr, model_validator

from app.retrieval_config import RetrievalSettings


class FileStoreSettings(RetrievalSettings):
    # "local" keeps files in file_store_dir across restarts; "s3" uses any S3-compatible
    # bucket (Cloudflare R2 in production), set by the s3_* values below.
    file_store: Literal["memory", "local", "s3"] = "memory"
    file_store_dir: Path = Path("../../data/cache/files")

    s3_bucket: str = ""
    # For R2: https://<account_id>.r2.cloudflarestorage.com
    s3_endpoint_url: str = ""
    s3_access_key_id: str = ""
    s3_secret_access_key: SecretStr | None = None
    # R2 accepts "auto"; AWS S3 needs a real region.
    s3_region: str = "auto"
    # Added in front of every key, so a bucket can be shared.
    s3_prefix: str = ""
    # Per request. An upload waits on the store, so this stays short.
    s3_timeout_s: float = Field(default=5.0, gt=0)

    @model_validator(mode="after")
    def _check_the_bucket_is_complete(self) -> Self:
        if self.file_store != "s3":
            return self
        secret = self.s3_secret_access_key
        missing = [
            name
            for name, present in (
                ("S3_BUCKET", bool(self.s3_bucket)),
                ("S3_ENDPOINT_URL", bool(self.s3_endpoint_url)),
                ("S3_ACCESS_KEY_ID", bool(self.s3_access_key_id)),
                ("S3_SECRET_ACCESS_KEY", secret is not None and bool(secret.get_secret_value())),
            )
            if not present
        ]
        if missing:
            raise ValueError(f"file_store=s3 needs CLAUSECHECK_{', CLAUSECHECK_'.join(missing)}")
        return self
