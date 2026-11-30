"""Keeps query strings out of uvicorn's access log.

Google sends the browser back to /auth/google/callback with the authorisation code and the state in the query string.
Uvicorn writes the path with its query string to the access log, which ends up in `docker logs`. ASVS 5.0 16.2.5 asks
for sensitive data to be kept out of logs, so the query string is cut off before the line is written. No route of
Franca's API needs its query string in the log to find a fault.
"""

import logging

ACCESS_LOGGER = "uvicorn.access"
# The position of the path in the arguments of uvicorn's access log record: (client, method, path, HTTP version, status).
PATH_ARGUMENT = 2


class QueryStringFilter(logging.Filter):
    """Cuts the query string off the path in an access log record. The record is kept."""

    def filter(self, record: logging.LogRecord) -> bool:
        args = record.args
        if isinstance(args, tuple) and len(args) > PATH_ARGUMENT:
            path = args[PATH_ARGUMENT]
            if isinstance(path, str):
                record.args = (*args[:PATH_ARGUMENT], path.split("?", 1)[0], *args[PATH_ARGUMENT + 1 :])
        return True


def keep_query_strings_out_of_the_access_log() -> None:
    """Adds the filter to uvicorn's access logger, once, also when the app is made more than once."""
    logger = logging.getLogger(ACCESS_LOGGER)
    if not any(isinstance(existing, QueryStringFilter) for existing in logger.filters):
        logger.addFilter(QueryStringFilter())
