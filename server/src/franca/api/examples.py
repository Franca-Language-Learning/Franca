"""Parts of the API examples that several response models share.

The client's mock API answers with the examples, so they have to fit their schemas (tests/test_m1_contract.py). The
text is made up for the fixture pack "fx". The item keys are keys of the fixture pack in packs/fixture/.
"""

from pydantic.config import JsonDict

RUN_UUID = "6f1c2a4e-8b3d-4c5e-9f7a-1b2c3d4e5f60"
SESSION_UUID = "0b8e7d6c-5a4f-4e3d-8c2b-1a0f9e8d7c6b"
UNIT: JsonDict = {"key": "fx:unit:a1-u05", "type": "unit", "title": {"tl": "Fixture unit five", "en": "Fixture unit five in English"}}
LESSON_TITLE: JsonDict = {"tl": "Fixture lesson three", "en": "Fixture lesson three in English"}
GRAMMAR_POINT: JsonDict = {
    "key": "fx:grammar:niet-geen",
    "kind": "grammar_point",
    "label": {"tl": "Fixture grammar point", "en": "Fixture grammar point in English"},
}
WORD: JsonDict = {"key": "fx:lexeme:zakje", "kind": "lexeme", "label": {"tl": "fixture word", "en": "Fixture gloss"}}
# The opaque key of fx:lexeme:zakje on a recall card (franca.api.recall_keys, decision record 0010). It is made up.
RECALL_KEY = "fx:recall:jcdzcioxfrr33zvlnhc4bdstyi"
RULE_KEY = "fx:grammar:niet-geen-rule"
STEP_KEY = "fx:grammar:niet-geen-rule#ng-1"
SPEAKER: JsonDict = {"name": "Speaker one", "variety": "fx-north", "varietyName": "Northern fixture", "voice": "recorded"}
AUDIO: JsonDict = {
    "sha256": "9f86d081884c7d659a2feaa0c55ad015a3bf4f1b2b0b822cd15d6c15b0f00a08",
    "mime": "audio/ogg",
    "url": "/api/v1/media/9f86d081884c7d659a2feaa0c55ad015a3bf4f1b2b0b822cd15d6c15b0f00a08?expires=1764583200&signature=fixture",
    "expiresAt": "2026-12-01T10:00:00.000Z",
    "durationMs": 1800,
    "width": None,
    "height": None,
    "alt": None,
    "speaker": SPEAKER,
}
PICTURE: JsonDict = {
    "sha256": "2c26b46b68ffc68ff99b453c1d30413413422d706483bfa0f98a5e886266e7ae",
    "mime": "image/webp",
    "url": "/api/v1/media/2c26b46b68ffc68ff99b453c1d30413413422d706483bfa0f98a5e886266e7ae?expires=1764583200&signature=fixture",
    "expiresAt": "2026-12-01T10:00:00.000Z",
    "durationMs": None,
    "width": 800,
    "height": 600,
    "alt": {"tl": "Fixture alt text", "en": "Fixture picture description"},
    "speaker": None,
}
# A recall card has the description of its picture in English alone (decision record 0010).
RECALL_PICTURE: JsonDict = PICTURE | {"alt": {"tl": None, "en": "Fixture picture description"}}
# A recall card for fx:lexeme:zakje, in a lesson or a review.
RECALL: JsonDict = {
    "kind": "retrieval",
    "itemKey": RECALL_KEY,
    "direction": "recall",
    "cue": {"tl": None, "en": "Fixture gloss"},
    "picture": RECALL_PICTURE,
    "audio": None,
    "slots": [{"slot": 0, "rungs": [1, 3]}],
}
TYPED: JsonDict = {
    "kind": "typed",
    "segments": [
        {"text": "Fixture text before the gap ", "slot": None},
        {"text": None, "slot": 0},
        {"text": " fixture text after the gap.", "slot": None},
    ],
    "en": "Fixture sentence in English.",
    "slots": [{"slot": 0, "rungs": [1, 2, 3]}],
}
CHOICE: JsonDict = {
    "kind": "choice",
    "options": [
        {"no": 0, "text": {"tl": "Fixture option one.", "en": None}},
        {"no": 1, "text": {"tl": "Fixture option two.", "en": None}},
    ],
    "multiple": False,
    "rungs": [1, 3],
}
SCHEDULED: JsonDict = {
    "itemKey": "fx:grammar:niet-geen",
    "direction": "recall",
    "grade": 1,
    "gradeSource": "auto",
    "gradeChangeable": True,
    "scheduleUpdated": True,
    "nextDueAt": "2026-12-01T09:17:12.000Z",
}
WRONG_ANSWER: JsonDict = {
    "verdict": "wrong",
    "slots": [{"slot": 0, "verdict": "wrong", "expected": None, "expectedAudio": None}],
    "choices": [],
    "steps": [],
    "feedback": [
        {
            "slot": 0,
            "layer": "pack_rule",
            "errorType": "word_choice",
            "message": {"en": "Fixture feedback on the answer.", "tl": None},
            "span": [0, 4],
            "suggestion": None,
            "ruleKey": RULE_KEY,
            "stepKey": STEP_KEY,
        }
    ],
    "ladder": {"rung": 0, "next": 1},
}
