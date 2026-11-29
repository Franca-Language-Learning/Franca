"""The health route, which Docker, Gatus, the updater and the monthly restore test call to see whether the service works.

The route reads the database, so a database that is missing its schema, cannot be read or is on a disk that failed
gives 503, and the updater rolls back a release that cannot use the database (whole-app audit, RUNTIME-08). The result
of a read is reused for a few seconds, so that frequent calls of the route do not load the database.
"""

import threading
import time
from collections.abc import Callable

from fastapi import APIRouter, Response
from pydantic import BaseModel, ConfigDict
from sqlalchemy import Engine

from franca.platform import Settings, database_answers

# A result is reused for this long. Docker calls the route every 30 seconds and Gatus every minute.
REUSE_SECONDS = 5.0
# A call waits this long for a read that another call has started. Docker's health check gives up after 5 seconds.
WAIT_SECONDS = 2.0


class Health(BaseModel):
    # Each response model has an example; the client's mock API answers with it.
    model_config = ConfigDict(json_schema_extra={"examples": [{"status": "ok", "version": "0.1.0"}]})

    # "ok", or "database" when the database cannot be read.
    status: str
    version: str


class DatabaseCheck:
    """Whether the database answered its last read, with the result reused for reuse_for seconds. One call at a time
    reads the database. The others wait up to wait_for seconds for that read and take its result; when it takes
    longer, they answer False, because a database that does not answer within that time cannot serve learners."""

    def __init__(
        self,
        probe: Callable[[], bool],
        *,
        reuse_for: float = REUSE_SECONDS,
        wait_for: float = WAIT_SECONDS,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._probe = probe
        self._reuse_for = reuse_for
        self._wait_for = wait_for
        self._clock = clock
        self._reading = threading.Lock()
        self._result = False
        self._read_at: float | None = None

    def _fresh(self) -> bool:
        return self._read_at is not None and self._clock() - self._read_at < self._reuse_for

    def answers(self) -> bool:
        if self._fresh():
            return self._result
        if not self._reading.acquire(timeout=self._wait_for):
            return False
        try:
            # Another call may have read the database while this one waited.
            if not self._fresh():
                self._result = self._probe()
                self._read_at = self._clock()
            return self._result
        finally:
            self._reading.release()


def health_router(settings: Settings, engine: Engine) -> APIRouter:
    router = APIRouter(tags=["platform"])
    database = DatabaseCheck(lambda: database_answers(engine))

    @router.get(
        "/health",
        operation_id="getHealth",
        summary="Whether the service is running and can read its database",
        response_model=Health,
        responses={503: {"model": Health, "description": "The database cannot be read"}},
    )
    def get_health(response: Response) -> Health:
        response.headers["Cache-Control"] = "no-store"
        if not database.answers():
            response.status_code = 503
            return Health(status="database", version=settings.version)
        return Health(status="ok", version=settings.version)

    return router
