"""The runtime test with the real models (story E09-011).

These tests are skipped unless FRANCA_SPEECH_MODELS names the folder that runtime_test/fetch_models.py unpacked the
models into. In the pipeline, the same checks are run in the test image by the workflow speech-runtime.yml.
"""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from runtime_test import measure

MODELS = os.environ.get("FRANCA_SPEECH_MODELS")

pytestmark = [pytest.mark.models, pytest.mark.skipif(not MODELS, reason="FRANCA_SPEECH_MODELS is not set")]


@pytest.fixture(scope="module")
def report() -> measure.Report:
    assert MODELS
    return measure.run(Path(MODELS), threads=os.cpu_count() or 1)


def test_each_required_check_passes(report: measure.Report) -> None:
    failed = [f"{check.name}: {check.detail}" for check in report.checks if check.required and not check.passed]

    assert not failed


def test_the_speed_is_measured_for_each_model_on_the_10_second_clip(report: measure.Report) -> None:
    timed = {timing.model for timing in report.timings}

    assert timed == {*measure.VOICES, measure.PARAKEET, measure.WHISPER, measure.SILERO}
    for timing in report.timings:
        assert len(timing.runs_seconds) == measure.TIMED_RUNS
        assert timing.real_time_factor > 0


def test_the_report_is_written_as_markdown_and_json(report: measure.Report) -> None:
    text = measure.markdown(report)

    assert "Real time factor" in text
    assert report.as_json()["passed"] is report.passed
