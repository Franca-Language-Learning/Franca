"""Routes for the owner's screen for learners (story E02-008, decision record 0008): the list of learners, and disabling
and enabling a learner.

The owner is the only learner who can use them. Another learner gets 403 before the UUID in the path is looked up.
Disabling and enabling need a sign-in in the last 15 minutes (decision record 0006).
"""

from collections.abc import Callable
from typing import Annotated, Literal

from fastapi import APIRouter, HTTPException, Path, Response, status
from pydantic import BaseModel, ConfigDict, Field

from franca import identity
from franca.api.course_types import UUID_PATTERN, Timestamp
from franca.api.dependencies import NOT_SIGNED_IN, OWNER_SIGN_IN_AGAIN, Db, OwnerOnly, RecentlySignedInOwner
from franca.platform import utc_now

LearnerUuid = Annotated[str, Path(pattern=UUID_PATTERN, description="The learner's UUID from listLearners")]

# The answers of disabling and enabling, besides those for someone who is not signed in or not allowed.
LEARNER_CHANGE_ERRORS: dict[int | str, dict[str, str]] = {
    404: {"description": "There is no learner with this UUID"},
    409: {"description": "The learner is the owner, whose status cannot be changed (owner-cannot-be-disabled)"},
}


class LearnerOut(BaseModel):
    uuid: str = Field(description="The learner's UUID, by which the owner disables or enables them")
    displayName: str  # noqa: N815 (the API uses camelCase)
    email: str | None = Field(
        description="The address of the learner's Google account, or null when they have none. Only the owner can see it."
    )
    role: Literal["owner", "learner"]
    status: Literal["active", "disabled"] = Field(description="A disabled learner cannot sign in")
    createdAt: Timestamp  # noqa: N815


class LearnerList(BaseModel):
    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "learners": [
                        {
                            "uuid": "2f7e4c1a-9b3d-4e5f-8a6b-7c8d9e0f1a2b",
                            "displayName": "Alex",
                            "email": "owner@example.org",
                            "role": "owner",
                            "status": "active",
                            "createdAt": "2026-11-12T08:30:00.000Z",
                        },
                        {
                            "uuid": "7c6b5a49-3827-4165-9f0e-d1c2b3a49586",
                            "displayName": "Sam",
                            "email": "partner@example.org",
                            "role": "learner",
                            "status": "active",
                            "createdAt": "2026-11-20T19:05:00.000Z",
                        },
                        {
                            "uuid": "0a1b2c3d-4e5f-4a6b-8c7d-9e0f1a2b3c4d",
                            "displayName": "Robin",
                            "email": None,
                            "role": "learner",
                            "status": "disabled",
                            "createdAt": "2026-11-21T10:15:00.000Z",
                        },
                    ]
                }
            ]
        }
    )

    learners: list[LearnerOut] = Field(description="The owner and the other learners, the owner first")


def _learner(learner: identity.LearnerSummary) -> LearnerOut:
    return LearnerOut(
        uuid=learner.uuid,
        displayName=learner.display_name,
        email=learner.email,
        role=learner.role,
        status=learner.status,
        createdAt=learner.created_at,
    )


def _change(change: Callable[[], object]) -> Response:
    """Runs a change to a learner's status and gives its answer: 204, or 404 or 409 when the change is refused."""
    try:
        change()
    except identity.OwnerCannotBeDisabled as error:
        raise HTTPException(status.HTTP_409_CONFLICT, "owner-cannot-be-disabled") from error
    except LookupError as error:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "There is no learner with this UUID") from error
    return Response(status_code=status.HTTP_204_NO_CONTENT)


def learner_router() -> APIRouter:
    router = APIRouter(tags=["identity"])

    @router.get(
        "/learners",
        operation_id="listLearners",
        summary="The learners of this installation (owner only)",
        response_model=LearnerList,
        responses={**NOT_SIGNED_IN, 403: {"description": "Only the owner can see the learners"}},
    )
    def learners(db: Db, learner: OwnerOnly) -> LearnerList:
        """The owner and the learners who accepted an invitation, with their status. Story E02-008."""
        return LearnerList(learners=[_learner(each) for each in identity.list_learners(db, learner)])

    @router.post(
        "/learners/{learnerUuid}/disable",
        operation_id="disableLearner",
        summary="Disables a learner (owner only)",
        status_code=status.HTTP_204_NO_CONTENT,
        response_class=Response,
        responses={**NOT_SIGNED_IN, **OWNER_SIGN_IN_AGAIN, **LEARNER_CHANGE_ERRORS},
    )
    def disable(learnerUuid: LearnerUuid, db: Db, learner: RecentlySignedInOwner) -> Response:  # noqa: N803 - the name in the URL
        """The owner disables a learner, who then cannot sign in. The learner's sessions on all of their devices are
        ended at once. The request is idempotent, so disabling a learner who is disabled already gets 204. It needs a
        sign-in in the last 15 minutes (decision record 0006) and the anti-forgery token. Story E02-008."""
        return _change(lambda: identity.disable_learner(db, learner, learnerUuid, utc_now()))

    @router.post(
        "/learners/{learnerUuid}/enable",
        operation_id="enableLearner",
        summary="Enables a learner who was disabled (owner only)",
        status_code=status.HTTP_204_NO_CONTENT,
        response_class=Response,
        responses={**NOT_SIGNED_IN, **OWNER_SIGN_IN_AGAIN, **LEARNER_CHANGE_ERRORS},
    )
    def enable(learnerUuid: LearnerUuid, db: Db, learner: RecentlySignedInOwner) -> Response:  # noqa: N803 - the name in the URL
        """The owner enables a learner again. The sessions that were ended when the learner was disabled stay ended,
        and the learner has to sign in again. The request is idempotent, so enabling a learner who is active gets 204.
        It needs a sign-in in the last 15 minutes (decision record 0006) and the anti-forgery token. Story E02-008."""
        return _change(lambda: identity.enable_learner(db, learner, learnerUuid, utc_now()))

    return router
