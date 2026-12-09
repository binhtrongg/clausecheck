"""Domain errors of attachments; app/http/errors.py maps them to HTTP."""


class DocumentNotFoundError(Exception):
    """Missing, someone else's, or its files are gone."""


class DocumentNotReadyError(Exception):
    """Still pending, or failed."""


class AttachmentsTooLargeError(Exception):
    """Together the attachments do not fit the direct mode, and the RAG mode is not built yet."""
