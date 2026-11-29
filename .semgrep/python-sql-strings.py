# Test cases for python-sql-strings.yaml, run with semgrep --test (see tools/semgrep/run-semgrep.sh).
import sqlite3

import sqlalchemy
from sqlalchemy import text

connection = sqlite3.connect(":memory:")
name = "fx-word"

# ruleid: franca.python.sql-built-from-strings
connection.execute(f"SELECT * FROM word WHERE text = '{name}'")
# ruleid: franca.python.sql-built-from-strings
connection.execute("SELECT * FROM word WHERE text = '%s'" % name)
# ruleid: franca.python.sql-built-from-strings
connection.execute("SELECT * FROM word WHERE text = '{}'".format(name))
# ruleid: franca.python.sql-built-from-strings
connection.executescript("DELETE FROM word WHERE text = '" + name + "'")
# ruleid: franca.python.sql-built-from-strings
statement = text(f"SELECT * FROM word WHERE text = '{name}'")
# ruleid: franca.python.sql-built-from-strings
statement = sqlalchemy.text("SELECT * FROM word WHERE text = '%s'" % name)

# ok: franca.python.sql-built-from-strings
connection.execute("SELECT * FROM word WHERE text = ?", (name,))
# ok: franca.python.sql-built-from-strings
statement = text("SELECT * FROM word WHERE text = :text")
# ok: franca.python.sql-built-from-strings
connection.execute("SELECT 1")
