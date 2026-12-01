"""The learner's day (decision record 0004): it starts at day_starts_hour, 04:00 by default, in the learner's time zone
(identity_learner.timezone), as in Anki, so that a lesson done in the evening comes back the next morning."""

from datetime import UTC, date, datetime, timedelta

import pytest
from hypothesis import given
from hypothesis import strategies as st
from memory_world import enrol_learner, make_world
from sqlalchemy import Connection

from franca import memory

BRUSSELS = memory.LearnerDay("Europe/Brussels", 4)


def utc(year: int, month: int, day: int, hour: int, minute: int = 0) -> datetime:
    return datetime(year, month, day, hour, minute, tzinfo=UTC)


def test_a_moment_before_the_start_hour_belongs_to_the_day_before() -> None:
    # 03:59 in Brussels in winter is 02:59 UTC.
    assert BRUSSELS.day_of(utc(2026, 12, 2, 2, 59)) == date(2026, 12, 1)


def test_the_day_starts_at_the_start_hour_in_the_learner_time_zone() -> None:
    assert BRUSSELS.day_of(utc(2026, 12, 2, 3, 0)) == date(2026, 12, 2)


def test_the_day_ends_at_the_next_start_hour() -> None:
    # A lesson at 21:00 in Brussels: the day ends at 04:00 the next morning, which is 03:00 UTC in winter.
    assert BRUSSELS.end_of_day(utc(2026, 12, 1, 20, 0)) == utc(2026, 12, 2, 3, 0)
    # At 02:00 in Brussels the learner is still in the day before, which ends two hours later.
    assert BRUSSELS.end_of_day(utc(2026, 12, 2, 1, 0)) == utc(2026, 12, 2, 3, 0)


def test_the_end_of_the_day_is_in_summer_time_after_the_clocks_change() -> None:
    # On 29 March 2026 the clocks in Brussels go forward. 04:00 local on 30 March is 02:00 UTC.
    assert BRUSSELS.end_of_day(utc(2026, 3, 29, 12, 0)) == utc(2026, 3, 30, 2, 0)
    assert BRUSSELS.day_of(utc(2026, 3, 29, 12, 0)) == date(2026, 3, 29)


def test_with_a_start_hour_of_midnight_the_learner_day_is_the_calendar_day() -> None:
    tokyo = memory.LearnerDay("Asia/Tokyo", 0)
    assert tokyo.day_of(utc(2026, 12, 1, 15, 30)) == date(2026, 12, 2)
    assert tokyo.end_of_day(utc(2026, 12, 1, 15, 30)) == utc(2026, 12, 2, 15, 0)


def test_the_learner_day_is_read_from_the_learner_of_the_enrolment(connection: Connection) -> None:
    world = make_world(connection)
    enrolment = enrol_learner(connection, world, timezone="America/New_York", day_starts_hour=5)

    assert memory.learner_day(connection, enrolment) == memory.LearnerDay("America/New_York", 5)


def test_an_unknown_enrolment_is_refused(connection: Connection) -> None:
    with pytest.raises(memory.UnknownEnrolment):
        memory.learner_day(connection, 10_000)


@given(
    moment=st.datetimes(min_value=datetime(2020, 1, 1), max_value=datetime(2035, 12, 31), timezones=st.just(UTC)),
    zone=st.sampled_from(["Europe/Brussels", "Europe/Amsterdam", "America/New_York", "Asia/Tehran", "Pacific/Auckland", "UTC"]),
    hour=st.integers(min_value=0, max_value=23),
)
def test_each_moment_is_before_the_end_of_its_day_and_the_end_starts_the_next_day(moment: datetime, zone: str, hour: int) -> None:
    day = memory.LearnerDay(zone, hour)
    end = day.end_of_day(moment)
    assert moment < end <= moment + timedelta(hours=26)
    assert day.day_of(end) == day.day_of(moment) + timedelta(days=1)
    assert day.day_of(end - timedelta(milliseconds=1)) == day.day_of(moment)
