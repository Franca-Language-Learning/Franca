# Franca server

The application service: the HTTP API in `franca.api`, twelve modules for the learning engine, and `franca.platform` for settings, database access and logging. Each module's `__init__.py` says what it is for.

```sh
uv run pytest                 # tests, including the contract and tool tests
uv run mypy                   # type check
PYTHONPATH=src uv run lint-imports   # layers: api, then modules, then platform
```

The tests in `tests/spec/` are the acceptance tests from the specification of 11 and 21 November 2026.

## Building a language pack

The pack builder (story E03-002) is run on a pack folder. When the pack passes its checks and its answer tests, a pack file such as `fx-0.1.0.franca-pack.zip` is written. From this folder:

```sh
PYTHONPATH=src uv run python -m franca.catalogue ../packs/fixture <output folder>
```

For a pack that has had a version before, name the pack file of each earlier version after the output folder, for example `fx-0.1.0.franca-pack.zip fx-0.2.0.franca-pack.zip`. The words then keep the keys they had, and no key that an earlier version used is given to a new word (story E03-007).

The checks, the form of the problem lines and the contents of the pack file are described at the top of `src/franca/catalogue/pack_build.py`.

## Media files

Media files are kept on disk by their SHA-256, in the folder that `FRANCA_MEDIA_PATH` names. Without it, the folder is `media` beside the database, which is `/data/media` in the bundle and is in the backup with the database. A file added twice is stored once. The layout and the way files are added are described at the top of `src/franca/platform/media_store.py`.

Learners fetch a file through a signed link that works for three to four hours (`src/franca/api/media_links.py`). The file route answers range requests, so audio and video can be sought, and it serves a file when the active version of a pack uses it (`src/franca/api/media.py`).

## How answers are graded

The learner does not rate a card (story E05-003). The grade depends on whether the answer is right and on the help the learner opened before answering. The time the learner took is used when a right answer was given with no help. The code and the list of decisions are in `src/franca/memory/grading.py`.

These rows are from the design note `backend-and-technology-decisions.md`. The design notes are kept outside this repository.

| What happened | Grade |
|---|---|
| Wrong, or right only after the model answer | Again |
| Right after a prompt or a hint | Hard |
| Right first time, slower than 1.5 times the learner's usual time for that kind of card | Good |
| Right first time and quick | Easy |

The owner decided on 11 November that a right answer reached with step by step (Stap voor stap) is Hard and cannot be changed, and that time is used to choose between Good and Easy and for nothing else.

The lead session decided these points on 1 December 2026, where the design is silent:

- A right answer with no help is Easy when its time is 1.5 times the usual time or less, and Good when it is slower. With no time it is Good.
- A right answer after the hint is Hard. After the model answer was shown, the answer is Again.
- After step by step, a right answer is Hard and a wrong one is Again, and neither grade can be changed. This is the case in any input mode, because decision record 0004 says that the help ladder is the same in every exercise, choices included.
- The grade is based on the checker's verdict. Whether an answer the checker calls almost right counts as right is up to the checker.
- Other answers that were not typed are not graded here. For those answers the result says that the learner has to choose a grade (story E05-011).
- The usual time is the median time of the learner's latest 50 answers of the same kind that were right with no help. A kind of card is its direction and the way the answer was given, for example a recall card answered by typing. Until there are 10 such answers, the usual time is 15 seconds.

A time that is too long or too short is treated as not known (story E06-012). A time over 10 minutes is saved with no time, because the learner has most likely left the exercise (`MAX_LATENCY` in `src/franca/study/lesson_runs.py`). A typed answer timed under 300 ms is graded as an answer with no time, so a right answer with no help is Good. A person needs about 200 to 250 ms to press one key when a light comes on, and a typed answer takes longer, because the learner has to read the prompt and type the answer. A time under 300 ms comes from a fault, for example in the device clock. Neither kind of time counts towards the usual time.

The factor of 1.5, the numbers 50, 10 and 15 seconds and the 300 ms are named constants at the top of `grading.py`. The design says the factor is a starting value, to be tuned on the review data.

In a lesson run, a typed answer is checked with the learner's typo and accent setting (`typo_tolerance` in `identity_preferences`, with `accents_strict` for a learner who has not changed it). The checker is also given the other forms of the words and chunks that the activity uses, which are the lemmas and inflected forms of its words and the texts of its chunks in the pack. An answer that is a typo away from the right answer but is another form of one of those words, such as another form of the verb, is wrong. The same is true of the other article when the activity uses the article as a word. The rules are in `src/franca/checking/answers.py`.

An answer that is sent again gets the result it had the first time, also when the learner has changed the setting in between. The setting the answer was checked with is saved with it (`typo_tolerance` in `study_attempt`, story E06-013), and the gaps are checked again with that setting. Answers saved before migration 0008 have no saved setting. For those, the verdict is the one the answer was saved with, and the gaps are checked again with a setting that gives that verdict. The same is done for an answer whose saved setting gives another verdict now, as it can after a change to the checker. For a wrong answer with several gaps from before migration 0008, a gap that was almost right the first time can be wrong the second time, or the other way round.
