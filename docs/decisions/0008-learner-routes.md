---
status: accepted
date: 2026-12-01
decision-makers: lead session
---

# Routes for the owner's screen for learners

The lead session accepted this record on 1 December 2026.

## Context and problem statement

Story E02-008 is the owner's screen for learners. On it the owner sees who uses the installation, disables or enables a learner, and withdraws an invitation that has not been accepted. The server can disable and enable a learner and withdraw an invitation (`franca.identity`), but the API had no routes for them, and the M1 contract was frozen in decision record [0004](0004-m1-contracts.md). Under that record, a change after the freeze is a story of its own.

What has to be added to the contract so that the screen can be built against the mock API?

## Decision outcome

These operations are added to `contracts/openapi.yaml`. Each one has `x-franca-stub: true` and answers 501 until it is built in story E02-008, as was done for the M1 routes.

| Operation | Route | Answer |
|---|---|---|
| `listLearners` | `GET /api/v1/learners` | 200 with `LearnerList`, the owner included |
| `disableLearner` | `POST /api/v1/learners/{learnerUuid}/disable` | 204 |
| `enableLearner` | `POST /api/v1/learners/{learnerUuid}/enable` | 204 |
| `withdrawInvitation` | `DELETE /api/v1/invitations/{invitationId}` | 204 |

The owner is the only learner who can use them. Another learner gets 403. Disabling and enabling are idempotent. When a learner is disabled, all of their sessions are ended, and enabling the learner again does not bring the sessions back. The owner cannot be disabled, and a request to disable or enable the owner gets 409 with the detail `owner-cannot-be-disabled`. An invitation that is accepted, withdrawn or expired cannot be withdrawn, and the request gets 404.

The three routes that change something need the anti-forgery token and a sign-in in the last 15 minutes, as in decision record [0006](0006-session-timeouts.md). With an older sign-in, the answer is 403 with the detail `sign-in-again`.

Two changes are made to the invitations that the built routes give:

- `InvitationOut` has an integer `id`. It is an added field in an answer, so it is not a breaking change.
- `InvitationOut.status` is an enum of `open`, `accepted`, `withdrawn` and `expired`, which are the values the server gives. The breaking-change check in the pipeline (oasdiff) is run on the pull request to show that clients are not broken by this.

An invitation is withdrawn by its id and not by its e-mail address. An address in a path is written to the access logs and the browser's history. With the id in the path, the address is in neither. The server's existing function withdraws by address, so a function that takes the id is added in story E02-008.

The tests of the contract are in `server/tests/test_learner_routes_contract.py`. The tests of what the routes do once they are built are skipped until the routes are taken out of `STUBS` in `server/tests/test_stub_routes.py` in story E02-008.

### Consequences

- The owner's screen can be built against the mock API before the server has the routes.
- `test_m1_contract.py` lists the four new paths as added after the freeze, so that a path added without a record is still found.
- A later breaking change to these routes is reported by oasdiff, as for the M1 routes, and needs a new API version.
