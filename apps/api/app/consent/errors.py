class ConsentRequiredError(Exception):
    """The caller has not accepted the current data notice."""


class NoticeOutdatedError(Exception):
    """The caller accepted a version of the notice that is no longer current."""
