"""The one place that builds a boto3 client for an S3-compatible endpoint."""

from typing import TYPE_CHECKING

import boto3
from botocore.config import Config
from pydantic import SecretStr

if TYPE_CHECKING:
    from types_boto3_s3.client import S3Client

# Few retries and short timeouts: an upload waits on this call, so it must fail fast and say so.
_MAX_ATTEMPTS = 2


def create_s3_client(
    endpoint_url: str,
    access_key_id: str,
    secret_access_key: SecretStr,
    region: str,
    timeout_s: float,
) -> "S3Client":
    return boto3.client(
        "s3",
        endpoint_url=endpoint_url,
        aws_access_key_id=access_key_id,
        aws_secret_access_key=secret_access_key.get_secret_value(),
        region_name=region,
        config=Config(
            connect_timeout=timeout_s,
            read_timeout=timeout_s,
            retries={"max_attempts": _MAX_ATTEMPTS, "mode": "standard"},
        ),
    )
