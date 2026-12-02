"""What would give away the answers that the fixture lesson hides, read from the pack files and not from the server
(decision record 0010). It is looked for in the responses of the lesson, the review cards and the help ladder."""

import json
from pathlib import Path
from typing import Any

import yaml
from catalogue_fixture_pack import FIXTURE


def hides_words(card: dict[str, Any]) -> bool:
    """Whether a card of the pack hides a word until the learner answers: a recall card, or an activity with gaps."""
    recall = card["type"] == "retrieval_card" and card.get("direction") == "recall"
    return recall or any("slot" in segment for segment in card.get("segments", []))


def hidden_answers(pack: Path = FIXTURE) -> dict[str, set[str]]:
    """For each card of the fixture lesson that hides a word, the text that gives its answer away, read from the pack
    files and not from the server. That is the accepted answers, and for each production target that is a word or a
    chunk its item key, lemma or text, forms, picture descriptions in the course language and the content hashes of its
    recordings. A grammar point is left out: its key names the rule that the rule card shows (decision record 0010)."""
    entries = {}
    for path in [*pack.glob("lexicon/*.yaml"), *pack.glob("chunks/*.yaml")]:
        document = yaml.safe_load(path.read_text(encoding="utf-8"))
        entries[document["key"]] = document
    lesson = yaml.safe_load((pack / "course/u05-l03.lesson.yaml").read_text(encoding="utf-8"))
    answers: dict[str, set[str]] = {}
    for card in lesson["activities"]:
        if not hides_words(card):
            continue
        words = {accepted["text"] for answer in card.get("answers", []) for accepted in answer["accepted"]}
        for target in card.get("production_targets", []):
            if target not in entries:
                continue
            entry = entries[target]
            words |= {target, *(entry[name] for name in ("lemma", "text_tl") if name in entry)}
            words |= {form["form"] for form in entry.get("forms", [])}
            pictures = [picture for sense in entry.get("senses", []) for picture in sense.get("pictures", [])]
            words |= {picture["alt"]["tl"] for picture in pictures if picture.get("alt", {}).get("tl")}
            words |= {recording["media"] for recording in entry.get("pronunciations", []) if "media" in recording}
        answers[card["id"]] = words
    return answers


def leaks(body: Any, answers: dict[str, set[str]]) -> list[str]:
    """The hidden answers that are in a response, as <card>: <text>."""
    text = json.dumps(body, ensure_ascii=False).casefold()
    return [f"{card}: {word}" for card, words in answers.items() for word in sorted(words) if word.casefold() in text]
