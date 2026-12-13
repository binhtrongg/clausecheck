"""An in-memory stand-in for the three boto3 calls S3FileStore makes, with failures on demand."""

import io

from botocore.exceptions import ClientError, ConnectTimeoutError


def _client_error(code: str, status: int) -> ClientError:
    # ClientError reads only these keys; the typed dict wants more, which a fake has no use for.
    response = {"Error": {"Code": code}, "ResponseMetadata": {"HTTPStatusCode": status}}
    return ClientError(response, "op")  # type: ignore[arg-type]


class FakeS3Client:
    def __init__(self) -> None:
        self.objects: dict[tuple[str, str], bytes] = {}
        # Set to make every call fail: "timeout" or an S3 error code such as "InternalError".
        self.fail_with: str | None = None

    def _maybe_fail(self) -> None:
        if self.fail_with == "timeout":
            raise ConnectTimeoutError(endpoint_url="https://fake.invalid")
        if self.fail_with is not None:
            raise _client_error(self.fail_with, 500)

    def put_object(self, *, Bucket: str, Key: str, Body: bytes) -> None:
        self._maybe_fail()
        self.objects[(Bucket, Key)] = Body

    def get_object(self, *, Bucket: str, Key: str) -> dict[str, io.BytesIO]:
        self._maybe_fail()
        if (Bucket, Key) not in self.objects:
            raise _client_error("NoSuchKey", 404)
        return {"Body": io.BytesIO(self.objects[(Bucket, Key)])}

    def delete_object(self, *, Bucket: str, Key: str) -> None:
        self._maybe_fail()
        self.objects.pop((Bucket, Key), None)
