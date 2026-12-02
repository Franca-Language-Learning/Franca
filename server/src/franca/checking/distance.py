"""The Damerau-Levenshtein distance between two words, and the number of typos allowed in a word (story E07-001)."""

from __future__ import annotations

# A slip in a short word is more often another word than a typo, so a word of three letters or fewer has no room for
# a typo. A word of four to seven letters has room for one, and a longer word for two.
SHORTEST_WORD_WITH_ONE_TYPO = 4
SHORTEST_WORD_WITH_TWO_TYPOS = 8


def typos_allowed(length: int) -> int:
    """The largest distance from an accepted word, of this many characters, at which a typed word is a typo."""
    if length >= SHORTEST_WORD_WITH_TWO_TYPOS:
        return 2
    if length >= SHORTEST_WORD_WITH_ONE_TYPO:
        return 1
    return 0


def damerau_levenshtein(first: str, second: str) -> int:
    """The number of characters added, left out, changed, or swapped with their neighbour that turn first into second.

    This is the unrestricted distance (Lowrance and Wagner, 1975), in which a swapped pair can be edited again, so
    "ca" and "abc" are at a distance of 2. Unlike the restricted distance it is a metric, with the triangle inequality.
    """
    # rows[i + 1][j + 1] is the distance between first[:i] and second[:j]; row 0 and column 0 hold a bound larger than
    # any distance, so that a swap is never taken from outside the strings.
    bound = len(first) + len(second)
    rows = [[bound] * (len(second) + 2)]
    rows += [[bound, *range(len(second) + 1)]]
    rows += [[bound, i, *([0] * len(second))] for i in range(1, len(first) + 1)]
    last_row_of: dict[str, int] = {}
    for i in range(1, len(first) + 1):
        last_column_with_match = 0
        for j in range(1, len(second) + 1):
            k = last_row_of.get(second[j - 1], 0)
            m = last_column_with_match
            cost = 0 if first[i - 1] == second[j - 1] else 1
            if cost == 0:
                last_column_with_match = j
            rows[i + 1][j + 1] = min(
                rows[i][j] + cost,
                rows[i + 1][j] + 1,
                rows[i][j + 1] + 1,
                rows[k][m] + (i - k - 1) + 1 + (j - m - 1),
            )
        last_row_of[first[i - 1]] = i
    return rows[len(first) + 1][len(second) + 1]
