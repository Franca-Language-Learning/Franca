"""uvicorn's access log, without the query string of each request.

Sign-in with Google comes back to /api/v1/auth/google/callback with a one-time code and the state in the query string,
and signed media links have their expiry and signature there. These values are not kept in the log (whole-app audit,
PRIV-01 and RUNTIME-14). The path and the status are kept, with the client's address.
"""

import logging

ACCESS_LOGGER = "uvicorn.access"


def _without_query(value: object) -> object:
    # uvicorn passes the request target ("/path?query") as one of the arguments of its access line. A client address
    # ("172.18.0.5:51234") does not start with a slash.
    if isinstance(value, str) and value.startswith("/") and "?" in value:
        return value.split("?", 1)[0]
    return value


class LeaveOutQueryStrings(logging.Filter):
    """Removes the query string from the request target in each access line."""

    def filter(self, record: logging.LogRecord) -> bool:
        if isinstance(record.args, tuple):
            record.args = tuple(_without_query(value) for value in record.args)
        return True


def leave_out_query_strings() -> None:
    """Adds the filter to uvicorn's access logger, once. uvicorn configures its loggers before it calls the application
    factory, so the filter is kept."""
    access = logging.getLogger(ACCESS_LOGGER)
    if not any(isinstance(existing, LeaveOutQueryStrings) for existing in access.filters):
        access.addFilter(LeaveOutQueryStrings())
