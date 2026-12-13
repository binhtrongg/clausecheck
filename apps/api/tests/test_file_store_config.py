"""Settings and wiring of the file store flag."""

import pytest
from pydantic import ValidationError

from adapters.local_file_store import LocalFileStore
from adapters.s3_file_store import S3FileStore
from app.composition.storage import build_file_store
from app.config import Settings

S3_VALUES = {
    "file_store": "s3",
    "s3_bucket": "attachments",
    "s3_endpoint_url": "https://example.invalid",
    "s3_access_key_id": "key-id",
    "s3_secret_access_key": "key-secret",
}


def test_local_is_what_a_deployment_without_the_flag_gets() -> None:
    settings = Settings(file_store="local")
    assert isinstance(build_file_store(settings), LocalFileStore)


def test_s3_builds_the_bucket_store_without_any_network_call() -> None:
    assert isinstance(build_file_store(Settings.model_validate(S3_VALUES)), S3FileStore)


@pytest.mark.parametrize("missing", ["s3_bucket", "s3_endpoint_url", "s3_access_key_id"])
def test_s3_refuses_to_start_when_a_value_is_missing(missing: str) -> None:
    with pytest.raises(ValidationError, match="S3"):
        Settings.model_validate({**S3_VALUES, missing: ""})


def test_s3_refuses_to_start_without_the_secret() -> None:
    values = {k: v for k, v in S3_VALUES.items() if k != "s3_secret_access_key"}
    with pytest.raises(ValidationError, match="S3_SECRET_ACCESS_KEY"):
        Settings.model_validate(values)
