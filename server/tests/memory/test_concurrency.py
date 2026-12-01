"""Two requests at once for the same learner: cards are made once, and two answers to one card are scheduled one after
the other, so the stored card is the replay of its review log.

Each request has its own connection and transaction, as in the API. franca.platform.db starts each transaction with
BEGIN IMMEDIATE, so the second request waits for the first.
"""

from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from threading import Barrier

from memory_world import card_rows, enrol_learner, make_world
from sqlalchemy import Connection, Engine

from franca import memory

MORNING = datetime(2026, 12, 1, 8, 0, tzinfo=UTC)


def at_once[T](engine: Engine, work: Callable[[Connection], T], count: int = 2) -> list[T]:
    """Runs work in count threads that start together, each with a connection and transaction of its own."""
    barrier = Barrier(count)

    def one() -> T:
        barrier.wait()
        with engine.begin() as connection:
            return work(connection)

    with ThreadPoolExecutor(count) as pool:
        futures = [pool.submit(one) for _ in range(count)]
        return [future.result() for future in futures]


def test_two_first_meetings_at_once_make_the_cards_once(engine: Engine) -> None:
    with engine.begin() as connection:
        world = make_world(connection)
        enrolment = enrol_learner(connection, world)
    word = world.items["lexeme"]

    made = at_once(engine, lambda connection: memory.meet_item(connection, enrolment_id=enrolment, item_id=word, met_at=MORNING))

    with engine.connect() as connection:
        rows = card_rows(connection, enrolment, word)
    assert len(rows) == 2
    assert sorted(card_id for ids in made for card_id in ids) == sorted(int(str(row["card_id"])) for row in rows)
    assert sorted(len(ids) for ids in made) == [0, 2]


def test_two_answers_to_one_card_at_once_are_scheduled_one_after_the_other(engine: Engine) -> None:
    with engine.begin() as connection:
        world = make_world(connection)
        enrolment = enrol_learner(connection, world)
        memory.meet_item(connection, enrolment_id=enrolment, item_id=world.items["lexeme"], met_at=MORNING)
        card = int(str(card_rows(connection, enrolment, world.items["lexeme"])[0]["card_id"]))

    def answer(connection: Connection) -> memory.Scheduled:
        given = memory.Answer(enrolment, card, memory.GOOD, "auto", "review", MORNING + timedelta(minutes=1))
        return memory.schedule_answer(connection, given, now=MORNING + timedelta(minutes=2))

    results = at_once(engine, answer)

    with engine.connect() as connection:
        stored = memory.stored_card(connection, enrolment, card)
        assert memory.replay_card(connection, enrolment, card) == stored
    assert stored.reps == sum(result.schedule_updated for result in results) == 2
