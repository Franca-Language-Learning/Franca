"""The learner's day, which is Franca's one day boundary for a learner (decision record 0004).

The day starts at day_starts_hour, 04:00 by default, in the learner's time zone (identity_learner), as in Anki. An
answer given at 01:00 belongs to the day before. The review queue has the cards due before the day ends, so a card
from a lesson done in the evening, due a day later, is in the next morning's queue. The day of an answer is kept in the
review log (review_day). After a change of time zone, the day of a new answer is worked out in the new time zone.
"""

from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import Connection, text


class UnknownEnrolment(LookupError):
    """There is no enrolment with this id."""


@dataclass(frozen=True, slots=True)
class LearnerDay:
    """A learner's time zone (an IANA name) and the hour at which their day starts."""

    timezone: str
    starts_hour: int

    def day_of(self, moment: datetime) -> date:
        """The learner's day that a moment belongs to."""
        local = moment.astimezone(ZoneInfo(self.timezone))
        # Arithmetic on a datetime with a zoneinfo time zone is done on the wall clock, which is what the hour means.
        return (local - timedelta(hours=self.starts_hour)).date()

    def end_of_day(self, moment: datetime) -> datetime:
        """When the learner's day that a moment belongs to ends, in UTC: the next start hour on the wall clock.

        On the night that the clocks go forward, the start hour may not exist on the wall clock. The time is then read
        with the offset from before the change, which gives the moment of the change itself."""
        next_day = self.day_of(moment) + timedelta(days=1)
        return datetime.combine(next_day, time(self.starts_hour), tzinfo=ZoneInfo(self.timezone)).astimezone(UTC)


def learner_day(connection: Connection, enrolment_id: int) -> LearnerDay:
    """The day boundary of the learner of an enrolment."""
    row = connection.execute(
        text(
            "SELECT l.timezone, l.day_starts_hour FROM study_enrolment e JOIN identity_learner l USING (learner_id) "
            "WHERE e.enrolment_id = :enrolment"
        ),
        {"enrolment": enrolment_id},
    ).first()
    if row is None:
        raise UnknownEnrolment(enrolment_id)
    return LearnerDay(row.timezone, row.day_starts_hour)
