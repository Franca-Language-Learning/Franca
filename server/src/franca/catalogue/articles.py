"""The definite articles of a pack, and the other article of a noun (story E03-009).

When the definite articles of a pack's language differ by gender, they are in pack.yaml under definite_articles: the
article of a singular noun of each gender (by_gender, keyed by the Gender values of the lexicon files) and the article
of a plural noun (plural). For Dutch these are de for common gender, het for neuter, and de for the plural. The
mapping is imported into catalogue_definite_article_v, with the feature Gender for each gender and Number=Plur for the
plural.

The answer checker is given the other forms of the words and chunks of an activity (Course.other_forms, and the same
forms in the pack builder's answer tests). For a noun these include the other article, so that an answer with the
article of another gender is wrong rather than almost, and franca.checking names the error gender. The other article
is worked out from the noun's genders (the Gender feature, which has two values for a noun that takes both articles):

- The noun's own articles are the articles of its genders. The other articles in the singular are the articles of a
  gender that are not its own. A noun of both genders has none. A noun with no Gender, or with a gender that has no
  article in the pack, gets no article forms.
- The other articles in the plural are the articles of a gender other than the plural article. A pack with no plural
  article gets no plural forms.
- The other articles are forms on their own, for a gap with the article alone (het where de is right). An article of
  the noun's own genders is not a form on its own, because it is right in the singular, so a noun of both genders has
  neither article as a form on its own. The other articles are also forms with the lemma, for a gap with the article
  and the noun (het tafel where de tafel is right), and the other articles in the plural are forms with the plural
  forms (het tafels, also for a noun of both genders). The article and the noun are joined by one space.
- The plural forms are the forms in a paradigm cell whose Universal Dependencies features have Number=Plur. Forms in
  other cells, such as a diminutive, are left out, because their article need not be the article of the lemma's
  gender: a Dutch diminutive takes het.

Case is not modelled, so in a language whose articles change with case, such as German, the forms are those of the
nominative. An article that is joined to the noun, such as French l', is not handled.
"""

from __future__ import annotations

from collections.abc import Collection, Iterable, Mapping
from dataclasses import dataclass
from typing import Any

GENDER = "Gender"
NUMBER = "Number"
PLURAL = "Plur"


@dataclass(frozen=True, slots=True)
class DefiniteArticles:
    """The definite article of a singular noun of each gender, by Gender value, and of a plural noun, if the pack names
    one."""

    by_gender: Mapping[str, str]
    plural: str | None = None

    @classmethod
    def from_pack(cls, manifest: Mapping[str, Any]) -> DefiniteArticles | None:
        """The articles in a pack.yaml document, or None when it has none."""
        found = manifest.get("definite_articles")
        return None if found is None else cls(dict(found["by_gender"]), found.get("plural"))

    @classmethod
    def from_rows(cls, rows: Iterable[tuple[str, str, str]]) -> DefiniteArticles | None:
        """The articles in rows of catalogue_definite_article_v (feature, value, article), or None when there are no
        articles of a gender."""
        by_gender: dict[str, str] = {}
        plural = None
        for feature, value, article in rows:
            if feature == GENDER:
                by_gender[value] = article
            elif (feature, value) == (NUMBER, PLURAL):
                plural = article
        return cls(by_gender, plural) if by_gender else None

    @property
    def gender_articles(self) -> frozenset[str]:
        """The articles of a gender, which the error classes of franca.checking are given (GapContext.gender_articles)."""
        return frozenset(self.by_gender.values())

    def other_forms(self, genders: Collection[str], lemma: str, plurals: Collection[str]) -> set[str]:
        """The other articles of a noun of these genders, on their own and with the lemma and the plural forms, by the
        rules in the module docstring."""
        own = {self.by_gender[gender] for gender in genders if gender in self.by_gender}
        if not own:
            return set()
        others = self.gender_articles - own
        plural_others = self.gender_articles - {self.plural} if self.plural is not None else frozenset()
        return (
            set(others | (plural_others - own))
            | {f"{article} {lemma}" for article in others}
            | {f"{article} {plural}" for article in plural_others for plural in plurals}
        )


def is_plural_cell(ud_feats: str | None) -> bool:
    """Whether a paradigm cell with these Universal Dependencies features (for example Number=Plur|Tense=Past) is a
    plural cell."""
    return f"{NUMBER}={PLURAL}" in (ud_feats or "").split("|")
