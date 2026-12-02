"""The learner's preferences in identity_preferences that the server reads itself. The routes that show and change
the preferences are story E13-003.

A learner has no row until they change a preference, and a learner with no row has the defaults of the table
(contracts/db/tables.sql).
"""

from typing import cast

from sqlalchemy import Connection, text

from franca import checking


def typo_tolerance(connection: Connection, learner_id: int) -> checking.Tolerance:
    """The learner's typo and accent setting (identity_preferences.typo_tolerance), which the answer checker is given
    (story E06-012). checking.DEFAULT_TOLERANCE is the default of the column."""
    found = connection.execute(
        text("SELECT typo_tolerance FROM identity_preferences WHERE learner_id = :learner"), {"learner": learner_id}
    ).scalar_one_or_none()
    # The column's CHECK constraint holds the values of checking.Tolerance.
    return checking.DEFAULT_TOLERANCE if found is None else cast(checking.Tolerance, found)
