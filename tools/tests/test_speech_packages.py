"""Tests that keep the speech container's packages apart from the app's (story E09-011, decision record 0005).

The speech folder is GPL-3.0-or-later and has its own lockfile, speech/uv.lock. piper-tts (GPL-3.0-or-later) is
allowed in the dependency review in ci.yml, and that allowance cannot be limited to a folder. So a test fails when
piper-tts is in the app's lockfile. Updates of the speech packages are not merged by Renovate on their own, because
the speech runtime test is not a required check.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
# The packages of the speech lockfile whose licence is refused outside speech/ (the deny list in ci.yml).
SPEECH_ONLY = ["piper-tts"]


def locked_names(lockfile: Path) -> set[str]:
    return set(re.findall(r'^name = "([^"]+)"$', lockfile.read_text(encoding="utf-8"), flags=re.MULTILINE))


def test_the_speech_only_packages_are_in_the_speech_lockfile() -> None:
    assert set(SPEECH_ONLY) <= locked_names(ROOT / "speech" / "uv.lock")


def test_the_app_lockfile_has_no_speech_only_package() -> None:
    assert not set(SPEECH_ONLY) & locked_names(ROOT / "uv.lock")


def test_the_dependency_review_allows_only_the_speech_only_packages() -> None:
    ci = (ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
    allowed = re.search(r"allow-dependencies-licenses: (.+)", ci)

    assert allowed
    assert [name.strip() for name in allowed[1].split(",")] == [f"pkg:pypi/{name}" for name in SPEECH_ONLY]


def test_renovate_does_not_merge_speech_updates_on_its_own() -> None:
    rules = json.loads((ROOT / ".github" / "renovate.json").read_text(encoding="utf-8"))["packageRules"]
    speech_rules = [index for index, rule in enumerate(rules) if rule.get("matchFileNames") == ["speech/**"]]

    assert speech_rules
    rule = rules[speech_rules[-1]]
    assert rule["automerge"] is False
    # Later rules override earlier ones, so no rule after it may turn automerge on again.
    assert not any(later.get("automerge") for later in rules[speech_rules[-1] + 1 :])
