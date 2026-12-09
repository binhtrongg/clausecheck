"""Domain errors of attachments; app/http/errors.py maps them to HTTP."""


class DocumentNotFoundError(Exception):
    """Missing, someone else's, or its files are gone."""


class DocumentNotReadyError(Exception):
    """Still pending, or failed."""


# Fixed text, for the log and for a client that shows it. The HTTP body carries only the code.
ATTACHMENTS_TOO_LARGE_MESSAGE = (
    "Tài liệu đính kèm quá dài để đọc nguyên văn. Hãy đính kèm ít trang hơn."
)


class AttachmentsTooLargeError(Exception):
    """Together the attachments do not fit the direct mode, and the RAG mode is not built yet."""
