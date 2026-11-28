"""Routes for the learner's preferences (M1 contract, decision record 0004): where EN marks are shown, the English
switch and the grammar switch in the header, how strict the answer checker is about typos, and the learner's time zone.

The preferences are kept on the server, because a learner uses more than one device. A learner with no row in
identity_preferences has the defaults. Each route answers 501 until story E13-003 is done.
"""

from typing import Literal

from fastapi import APIRouter
from pydantic import BaseModel, ConfigDict, Field

from franca.api.course_types import STUB, not_built
from franca.api.dependencies import NOT_SIGNED_IN, SignedIn

EnMarks = Literal["everywhere", "content_only", "nowhere"]
TypoTolerance = Literal["strict", "accents_strict", "lenient"]
# An IANA time zone name, such as Europe/Brussels. The server checks that the zone exists.
TIME_ZONE_PATTERN = r"^[A-Za-z][A-Za-z0-9_+-]*(/[A-Za-z0-9_+-]+){0,2}$"


class Preferences(BaseModel):
    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "enMarks": "everywhere",
                    "englishSwitch": False,
                    "grammarSwitch": False,
                    "typoTolerance": "accents_strict",
                    "timeZone": "Europe/Brussels",
                }
            ]
        }
    )

    enMarks: EnMarks = Field(description="EN marks on every element, on lesson content alone, or nowhere. everywhere is the default")
    englishSwitch: bool = Field(description="The header switch that shows English for every element")
    grammarSwitch: bool = Field(description="The G switch in the header, which shows the grammar breakdown under every sentence")
    typoTolerance: TypoTolerance = Field(description="How the checker treats typos and accents in typed answers (story E07-001)")
    timeZone: str = Field(
        description="The learner's IANA time zone (identity_learner.timezone). The learner's day, and so the review queue, ends at "
        "day_starts_hour in this zone, 04:00 by default"
    )


class PreferencesIn(BaseModel):
    """The preferences to change. A field that is left out is not changed."""

    enMarks: EnMarks | None = None
    englishSwitch: bool | None = None
    grammarSwitch: bool | None = None
    typoTolerance: TypoTolerance | None = None
    timeZone: str | None = Field(
        default=None, pattern=TIME_ZONE_PATTERN, max_length=64, description="A time zone that does not exist is refused with 422"
    )


def preferences_router() -> APIRouter:
    router = APIRouter(tags=["identity"])

    @router.get(
        "/me/preferences",
        operation_id="getPreferences",
        openapi_extra=STUB,
        summary="The learner's display preferences",
        response_model=Preferences,
        responses=NOT_SIGNED_IN,
    )
    def get_preferences(learner: SignedIn) -> Preferences:
        """The learner's preferences, or the defaults when the learner has not changed any. Story E13-003."""
        not_built("E13-003")

    @router.patch(
        "/me/preferences",
        operation_id="updatePreferences",
        openapi_extra=STUB,
        summary="Changes some of the learner's display preferences",
        response_model=Preferences,
        responses=NOT_SIGNED_IN,
    )
    def update_preferences(body: PreferencesIn, learner: SignedIn) -> Preferences:
        """Changes the preferences given in the body and gives all of them. The request needs the anti-forgery token,
        as every change does. Story E13-003."""
        not_built("E13-003")

    return router
