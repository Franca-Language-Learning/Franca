"""The other article of a noun, worked out from its genders and the definite articles of the pack (story E03-009,
franca/catalogue/articles.py). The articles are those of the fx pack, fa and fo, and a made-up third gender."""

from franca.catalogue import DefiniteArticles

FX = DefiniteArticles({"Com": "fa", "Neut": "fo"}, plural="fa")


def test_a_noun_of_one_gender_has_the_other_article_alone_with_the_lemma_and_with_the_plural() -> None:
    assert FX.other_forms(["Com"], "blim", ["blimmen"]) == {"fo", "fo blim", "fo blimmen"}


def test_the_own_article_of_a_noun_is_not_a_form_on_its_own() -> None:
    # fo is the article of a neuter noun in the singular, and wrong only before the plural forms.
    assert FX.other_forms(["Neut"], "zakje", ["zakjes"]) == {"fa", "fa zakje", "fo zakjes"}


def test_a_noun_of_two_genders_with_different_articles_has_no_other_article_in_the_singular() -> None:
    assert FX.other_forms(["Com", "Neut"], "zakje", ["zakjes"]) == {"fo zakjes"}
    assert FX.other_forms(["Com", "Neut"], "zakje", []) == set()


def test_a_noun_of_two_genders_with_the_same_article_has_the_article_of_the_third_gender() -> None:
    # As in a lexicon that writes Dutch nouns as Masc and Fem, both with de.
    three = DefiniteArticles({"Masc": "fa", "Fem": "fa", "Neut": "fo"}, plural="fa")
    assert three.other_forms(["Masc", "Fem"], "blim", ["blimmen"]) == {"fo", "fo blim", "fo blimmen"}


def test_a_pack_with_no_plural_article_has_no_forms_with_the_plural() -> None:
    no_plural = DefiniteArticles({"Com": "fa", "Neut": "fo"})
    assert no_plural.other_forms(["Neut"], "zakje", ["zakjes"]) == {"fa", "fa zakje"}


def test_a_noun_with_no_gender_or_a_gender_with_no_article_has_no_article_forms() -> None:
    assert FX.other_forms([], "zakje", ["zakjes"]) == set()
    assert FX.other_forms(["Masc"], "zakje", ["zakjes"]) == set()
