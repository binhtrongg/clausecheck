"""One JSON object per log line, with the request id."""

import json
import logging
from datetime import UTC, datetime

from app.http.request_context import current_request_id

HTTP_FIELDS = ("http_method", "http_route", "http_status", "duration_ms")


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        entry: dict[str, str | int] = {
            "ts": datetime.fromtimestamp(record.created, UTC).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
            "request_id": current_request_id(),
        }
        for field in HTTP_FIELDS:
            value = getattr(record, field, None)
            if isinstance(value, str | int):
                entry[field] = value
        return json.dumps(entry, ensure_ascii=False)


def configure_logging() -> None:
    handler = logging.StreamHandler()
    handler.setFormatter(JsonFormatter())
    root = logging.getLogger()
    root.handlers = [handler]
    root.setLevel(logging.INFO)
