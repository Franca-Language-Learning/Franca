---
status: in review
date: 2026-11-28
decision-makers: product owner
---

# The contracts for M1, the first lesson end to end

The owner has been reviewing this record since 30 November 2026.

## Context and problem statement

M1 is unit 5, lesson 3 on the desktop screens. The lesson has EN marks and a help ladder for a wrong answer, and its answers are checked. Reviews are scheduled by FSRS. The milestone is reached when a pack built from Git has been imported, the M1 gates are running in the pipeline, and the owner has done the lesson twice and seen its review come back the next day.

The engine, interface and speech lanes build M1 at the same time. Each lane needs to know what the others give it before any of them has written the code. Which agreements are needed, and how are they kept stable while the lanes work?

## Decision outcome

The agreements are written as contracts and frozen in one pull request before the lanes start. They are the API, the database tables, the lesson file of a pack and the props of the interface components. The interface lane builds against `contracts/openapi.yaml` and the mock API made from it, without the server.

### The API

There are 27 new operations under `/api/v1`. Each one has its request and response models and an example of each answer, and it answers 501 Not Implemented until its story is built. The docstring of each route names that story.

| Area | Operations | Stories |
|---|---|---|
| Courses and enrolment | `listCourses`, `enrolInCourse` | E04-002 |
| Preferences | `getPreferences`, `updatePreferences` | E13-003 |
| Content | `getCourseTree`, `getUpNext`, `getUnitOverview`, `getLesson`, `getRuleCard`, `getWordCard`, `getInterfaceText`, `addLookup` | E04-002, E06-002, E13-011, E14-001, E14-002, E15-003, E15-004 |
| Media | `getMediaLink`, `getMediaFile` and `headMediaFile` (signed link, range requests) | E04-004 |
| Packs | `listPackVersions` (owner only) | E03-004 |
| Lesson runs | `startLessonRun`, `getLessonRun`, `completeActivity`, `submitAttempt`, `getHelp`, `finishLessonRun`, `getLessonSummary` | E06-001, E07-001 to E07-003, E07-008, E14-003 |
| Review | `getReviewQueue`, `getReviewHelp`, `answerReview`, `finishReviewSession` | E05-001 to E05-003, E07-008, E14-006 |

The routes follow the conventions of the routes from M0. They need a signed-in learner, and a request that changes something needs the anti-forgery token. An error has its reason in `detail`. JSON field names are in camel case. Times are UTC in ISO 8601 with milliseconds and Z, and a time in another form is refused with 422, because the database accepts no other form.

These choices are part of the contract:

- Items are named by their stable item keys, as `franca.catalogue` makes them, in paths as well as in bodies. An activity is named in paths by its id in the lesson file, and its item key is `<lesson key>#<activity id>`.
- A lesson run, a review session, an answer and a lookup each have a UUID made by the device. A request that is sent again is matched on the learner and the UUID together, is saved once and gets the same answer. A UUID that belongs to another learner is answered with 409 and no content, and nothing of the other learner's data is given. A lookup that names another learner's run is refused with 404.
- The help ladder has the three rungs of story E07-008, which replaces the ladder of E07-003. They come in the same order in every exercise, choices and reviews included: a tip that names a step of the rule, step by step, and the answer with a link to the rule card. `getHelp` and `getReviewHelp` save nothing. The device sends the highest rung the learner opened, on any gap, with the next answer, where it is saved as `help_rung` on the attempt. Each card of the answer is graded by that rung. If the learner used step by step on one gap, each card of a right answer is graded Hard. The rung comes from the device by design, so that answers given offline can be replayed later.
- An answer reached with step by step is graded Hard if it is right, and the grade cannot be changed. Each scheduled card in an answer, and each review result, has `gradeSource` and `gradeChangeable`, so that the change-grade link of story E05-011 is not shown for it.
- An answer to a card that is due, in a review or in a lesson, changes the card's schedule. This includes the FSRS learning and relearning steps on the same day, so a card answered wrong in the morning's lesson and due again that evening is changed by its review answer. Practice on a card that is not due (in a redo, a preview or a mixed run) changes the schedule once in the learner's day at most, as in `mixed_run_updates_schedule` in `franca.study` and in the design, where early practice does not reset scheduling. If an answer has changed the item's schedule earlier that day (query `schedule_updates_today` in `contracts/db/queries.sql`), the attempts of the practice are saved and the card's schedule is not changed. Each card in an answer, and each review result, has `scheduleUpdated`, which is true when the answer changed the schedule.
- A review card has the same exercise shapes as a lesson activity: typed, choice or retrieval, with its help rungs. A grammar card is reviewed as a sentence with a gap, as in the lesson it comes from. A card can come from more than one lesson activity, so each card has `exerciseKey` (`<lesson key>#<activity id>`), and the client sends it back with the answer and with a help request. Help can be asked for before the first answer of a session, with a session UUID that no answer has started yet.
- The review queue has the cards that are due before the end of the learner's day. The day ends at the learner's `day_starts_hour` (04:00 by default) in their time zone, as in Anki, so that a lesson done in the evening comes back the next morning. The time zone (`identity_learner.timezone`) is part of the preferences. The hour is the learner's existing `day_starts_hour`, which the AI budget uses for the learner's day as well, so that Franca has one day boundary for each learner.
- Enrolling is idempotent. A second `enrolInCourse` gives the enrolment the learner has. `listCourses` has the courses with an active pack version and the learner's enrolment in each, or null. The explanation depth is kept per course on the enrolment, with full as the default. Changing the depth, the daily minutes or the variety after enrolling comes with the settings screen (story E16-005).
- The EN mark setting, the two header switches and the time zone are kept on the server, because a learner uses more than one device.
- A lesson run's mode is asked for by the client. learn is for a lesson not completed, redo for a completed one, and preview for any lesson. A mode that does not fit the lesson is refused with 409. An unfinished run is resumed in its own mode, with one exception that was added on 2 December 2026 (see Changes after the freeze). An answer that is right, or an answer after the answer rung, marks its activity done. The client marks an activity with no answer done with `completeActivity`. Activities that are not done do not stop a run from ending.
- The interface text has a name for each element key in `catalogue_ui_element`, from the pack's `ui.yaml` where it has one, and the English name for the EN layer and as the fallback (story E13-011). The keys for M1 are in `contracts/db/seed.sql`: the lesson steps, the player's controls, the header switches and the rule card depths.
- Watch and listen has its variant (library clip, audio with photos or recording), the speakers with their variety for the label beside the player (story E15-016), and the words of each transcript line. A word has its range in the line, its timing, and its item and grammar point, so the learner can open the card of a word, and there is data for the G switch. The pack's word timings have no range, so the importer finds each word by looking for it in the line's text, in order. Words in other texts (the gaps' sentences, choice options, rule examples and review cues) have no item keys in M1 and cannot be tapped.
- An answer to an activity with several gaps is one attempt. A remark from the checker has the number of the gap it is about.
- A range in a text (a word in a transcript line, the part of an answer a remark is about, the focus of a rule example) is a start and an end in Unicode code points. The client converts them where it counts UTF-16 units.
- Rule explanations are sent as Markdown. The client renders them to elements and does not insert an HTML string, so they work under Trusted Types (story E02-004).
- The review queue has a `limit`. The other lists in M1 are short and are not split into pages.
- A request body over 64 KB is refused with 413 before it reaches a route (`franca.api.body_limit`). A route that takes larger uploads, such as recordings, will need its own limit.
- `listPackVersions` is for the owner. Another learner gets 403.

FastAPI leaves out null values when it writes the API description, and that took the null fields out of the examples. The mock API would then have answered without fields that the contract says are there. The examples are now put back as they are written in the models (`keep_nulls_in_examples` in `franca.api.app`), and there is a test that each example fits its schema.

### Routes that are not built yet, and API fuzzing

Story E18-007 runs Schemathesis against the API description and requires that no answer is a server error. A route that is not built answers 501, which is a server error. Each such route has `x-franca-stub: true` in `contracts/openapi.yaml`, and the fuzzing step leaves out the operations that have it. The story that builds a route takes the marker off it. `server/tests/test_stub_routes.py` covers each operation in the API: a route with the marker answers 501, so a marker that is left on a built route is found, and a route without the marker does not answer 501. The marker is not in the client's generated types.

### The contract tests

- `server/tests/test_m1_contract.py` lists each M1 route with its method, path, operation ID and schema names, and fails when one of them changes. It also compares the API's lists of values with the database's CHECK lists and seed data, and with the lesson schema. Each string and integer in an M1 request has a limit, so that input the database would refuse is refused with 422. The replay rule has a test with two learners. The rule of the schedule has a test for a due card answered earlier in the day, and one for practice on a card that is not due. These tests run once their routes are built.
- `client/src/contracts.test.ts` compares the props in `contracts/ui/components.ts` with the generated API types.
- `client/src/api/m1-contract.test.ts` calls the routes through the generated types and the mock API.

### The database

Most of the M1 tables were in the first migration. Migration 0003 adds what the routes need and the tables did not have:

- `identity_preferences.en_marks` (everywhere, content_only or nowhere, with everywhere as the default), `english_switch` and `grammar_switch` (off by default), for the EN marks and the header switches (story E13-003). The old column `english_layer` was dropped and `english_switch` took its place, so there is one column for the header EN switch. `english_layer` was on by default and no code used it. The header switch is off by default, so that the course language is shown first, and SQLite cannot change the default of a column in place.
- `study_session.lesson_mode`: learn, redo or preview, for a lesson run (story E06-002).
- `study_session.difficulty_rating`: how the lesson felt, from the end of the lesson, for the planner (story E14-003).
- `study_activity_completion`: the activities finished in a run, including a rule card or a recording, which have no answer, so that a resumed run opens at the right place (story E06-001).
- `checking_feedback.slot`: the gap that a remark is about.

Migration 0003 changes the schema and nothing else. No migration loads the reference data in `contracts/db/seed.sql` yet: the licences, activity types, interface element keys, error types, goals, tour parts, item kinds, AI prices and AI spending limits. The migration that loads it belongs to story E04-001, which has to be done before the importer (story E03-004). Its rows are added with inserts that leave a row that is there already as it is, so that a later version of `seed.sql` or of a pack can add rows.

### The lesson file

The lesson schema has the fields that the pack builder (story E03-002) and the importer (story E03-004) need for one lesson. For the lesson, these are its unit, position, role and English title. For an activity, they are:

- its type, prompt and media, and the grammar point and rule it is about
- for watch and listen, its variant, photos and speakers
- the text with its gaps and the English of the sentence, and the accepted answers for each gap, by variety
- the help for each gap or choice: the hint, the path through the rule for step by step, and the note shown with the answer
- the options of a choice activity
- the answer tests, which the builder runs

The new fields are optional in the schema, so that lesson files written before M1 still pass. The pack builder (story E03-002) requires them for any lesson included in a build, and this check is part of the builder's acceptance: a build with a lesson that has no unit, position, role, English title or activity types fails, and the lesson is named in the error. The fixture lesson in `packs/fixture/` has an example of each.

### The interface components

`contracts/ui/components.ts` has the props of the components M1 needs:

- the EN mark and the course-language text with its mark (E13-003)
- the lesson player and its step navigation (E15-001)
- watch and listen (E15-002, E15-016)
- the typed answer and the help ladder (E15-005, E07-008)
- the choice activity and the retrieval card, each with its help ladder (E15-006, E15-007)
- the result of a review answer and the review summary (E14-006)
- the rule card at three depths (E15-004) and the word gloss card (E15-003)
- the parts of the course home, the unit overview and the end of the lesson (E14-001 to E14-003)

Where a prop has a value from the API, such as a lesson status, the EN mark setting, a verdict, a span or a prompt, it has the API's type, so the client passes it on unchanged.

### Left for later milestones

- The warm-up, the prediction at its start, and the daily plan. Their rules are in `franca.study`, and their routes come with their stories.
- The choice of which speaker to hear, where a recording has more than one version.
- Speaking, role-play, partner tasks and AI feedback. In M1 these activities are shown in the player as coming later.
- The settings screen (story E16-005), with changes to an enrolment. The preferences can be read and changed through the API from M1 on.
- The first run and placement. In M1 the learner enrols with `enrolInCourse`.
- Offline answers and their replay.
- Tappable words outside transcripts.

### Changes after the freeze

A change to a contract after this pull request is merged is a story of its own. It changes the contract, its tests and the code on both sides in one pull request, and the lanes that use the contract are told. A change that oasdiff reports as breaking needs a new API version.

- Changed on 2 December 2026 (story E06-002): when learn or redo is asked for and the learner has an unfinished preview of the lesson, the preview is ended and a new learn or redo run is started. Before, the preview was resumed, and a preview does not complete a lesson, so a learner could work through the lesson and still not have it completed. When preview is asked for, an unfinished learn or redo run is resumed in its own mode, as before, so the learner's own run is not ended by a preview. Only the description of `startLessonRun` was changed in the API contract, and oasdiff reports no breaking change.
- Changed on 2 December 2026 (story E07-011): the help rung of an answer in a lesson run does not go down within the run. `submitAttempt` saves and grades an answer with the higher of the rung the device sends and the highest rung of the answers to the same activity in the run that were given before it, by `answeredAt`. Before, the rung the device sent was used as it was, so after a wrong answer with step by step, a right answer sent with rung 0 was graded Easy. The rung is one number for the answer, with no rung for each gap, so the rule is for the activity. `getHelp` saves nothing, so the rungs come from the saved answers. Answers given offline and replayed in the order they were given get the rungs they would have had if they had been sent online (story E05-004). An answer sent again gets the rung of its first send. Only the descriptions of `submitAttempt` and of the `helpRung` field of an answer were changed in the API contract, and oasdiff reports no breaking change.
- Changed on 3 December 2026 (story E13-014): the description of a picture in the component contract (`MediaSource.alt` in `contracts/ui/components.ts`) is a `PromptText`, with a course-language text and an English text, either of which may be null, as in the API's `MediaRef.alt`. Before, it was a `ContentText`, which needs a course-language text, so a description in English alone could not be passed without an empty course-language text in its place. A recall card's picture has the English description alone (decision record 0010). The API contract was not changed.
- Changed on 4 December 2026 (story E18-007): `finishGoogleSignIn` lists the 503 it answers when sign-in with Google is not configured, as `startGoogleSignIn` does. Before, the contract listed 303 alone for the callback, and the API fuzzing found the 503 on a server without Google. The route was not changed. Only the responses of `finishGoogleSignIn` were changed in the API contract, and oasdiff reports no breaking change.

### Consequences

- The interface lane can build the M1 screens against the mock API before the server has the routes.
- The engine lane has the tables and the shape of each answer, and builds the routes one story at a time.
- When a lane needs a route that is not in the contract, it is added as a story, so the gap is seen early.
