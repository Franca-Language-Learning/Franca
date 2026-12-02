"""Story E06-012: the learner's typo and accent setting (identity_preferences.typo_tolerance), as the answer checker
is given it in a lesson run. A learner with no row in identity_preferences has the default of the table."""

import pytest
from identity_helpers import NOW, sign_in
from sqlalchemy import Connection, text

from franca import checking, identity
from franca.platform import iso


def test_a_learner_with_no_preferences_has_the_default_tolerance(connection: Connection) -> None:
    learner = sign_in(connection)

    assert identity.typo_tolerance(connection, learner.learner_id) == checking.DEFAULT_TOLERANCE == "accents_strict"


def test_the_default_tolerance_is_the_default_of_the_column(connection: Connection) -> None:
    defaults = {row.name: row.dflt_value for row in connection.execute(text("PRAGMA table_info(identity_preferences)"))}

    assert defaults["typo_tolerance"] == f"'{checking.DEFAULT_TOLERANCE}'"


@pytest.mark.parametrize("tolerance", ["strict", "accents_strict", "lenient"])
def test_the_tolerance_is_the_one_the_learner_chose(connection: Connection, tolerance: str) -> None:
    learner = sign_in(connection)
    connection.execute(
        text("INSERT INTO identity_preferences (learner_id, typo_tolerance, updated_at) VALUES (:learner, :tolerance, :at)"),
        {"learner": learner.learner_id, "tolerance": tolerance, "at": iso(NOW)},
    )

    assert identity.typo_tolerance(connection, learner.learner_id) == tolerance


def test_each_learner_has_their_own_tolerance(connection: Connection) -> None:
    owner = sign_in(connection)
    identity.invite(connection, owner, "learner@example.org", NOW)
    other = sign_in(connection, "g-learner", "learner@example.org")
    connection.execute(
        text("INSERT INTO identity_preferences (learner_id, typo_tolerance, updated_at) VALUES (:learner, 'lenient', :at)"),
        {"learner": owner.learner_id, "at": iso(NOW)},
    )

    assert identity.typo_tolerance(connection, owner.learner_id) == "lenient"
    assert identity.typo_tolerance(connection, other.learner_id) == "accents_strict"
