"""Reading the active version of a pack, for the course routes (story E04-002).

A course is the active version of a language's pack (view catalogue_active_version). Course has a method for each
kind of row a route needs, and most methods read their rows with one query. The number of queries for a unit does not
grow with the number of its lessons. For a lesson it grows with the number of its retrieval cards, because the word,
the picture and the recording of a card are read for that card alone (a few queries each). The rows are the models in
models.py.

The other forms of an activity, which the answer checker is given, are read with up to eight queries (other_forms),
however many words the activity uses. Four of them are for the other article of each noun (story E03-009,
franca/catalogue/articles.py).

The rule card of a grammar point (story E15-004) is read with eight queries, however large the card is
(RuleCardRows).

Items are shown with a label: the words to show for the item in the course language and in English (ItemLabel). An
item that the active version does not describe has no label. The fixture pack has such items, because its lesson
names lessons and words that are not in the pack (packs/CLAUDE.md).
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Collection, Iterable
from dataclasses import dataclass

from sqlalchemy import Select, select
from sqlalchemy.orm import Session

from franca.catalogue.articles import GENDER, DefiniteArticles, is_plural_cell
from franca.catalogue.models import (
    Activity,
    ActivityUse,
    AlignmentToken,
    CanDo,
    Chunk,
    CourseNode,
    DefiniteArticle,
    Explanation,
    Form,
    GrammarPoint,
    Item,
    Lesson,
    LessonItem,
    LessonReturn,
    Lexeme,
    LexemeFeature,
    MediaAsset,
    NodeCanDo,
    Pack,
    PackVersion,
    ParadigmCell,
    Picture,
    Pronunciation,
    Rule,
    RuleExample,
    RuleException,
    RuleStep,
    RuleStepOutcome,
    Scenario,
    Sense,
    Sound,
    SoundContrast,
    Speaker,
    TranscriptLine,
    Variety,
)

# The item kinds that are written as words of the course language.
WORD_KINDS = ("lexeme", "sense", "chunk")


@dataclass(frozen=True, slots=True)
class ItemLabel:
    """The words shown for an item: for a word its lemma and the gloss of its first sense, for a grammar point or a
    course node its title."""

    key: str
    kind: str
    tl: str
    en: str


@dataclass(frozen=True, slots=True)
class SpeakerInfo:
    """A speaker of the pack, with the variety they speak."""

    key: str
    name: str
    variety_code: str
    variety_name: str
    voice: str


@dataclass(frozen=True, slots=True)
class WordMedia:
    """The picture and the recording shown with a word on a retrieval card, where the pack has them."""

    picture: Picture | None
    recording: Pronunciation | None
    speaker: SpeakerInfo | None


@dataclass(frozen=True, slots=True)
class RuleCardRows:
    """The rows of a grammar point's rule card in one pack version. The explanations are not sorted. The rules are in
    item key order and the steps are in position order within their rule. The outcomes, examples and exceptions are in
    the order of their numbers. keys has the item key of each item id that these rows refer to."""

    point: GrammarPoint
    explanations: list[Explanation]
    rules: list[Rule]
    steps: list[RuleStep]
    outcomes: list[RuleStepOutcome]
    examples: list[RuleExample]
    exceptions: list[RuleException]
    keys: dict[int, str]


def open_course(session: Session, language: str) -> Course | None:
    """The course of the language, or None when its pack has no active version."""
    found = session.execute(
        select(Pack, PackVersion)
        .join(PackVersion, PackVersion.pack_id == Pack.pack_id)
        .where(Pack.language == language, PackVersion.status == "active")
    ).first()
    return None if found is None else Course(session, found[0], found[1])


class Course:
    """The rows of one pack version. Nothing is kept between calls: a method reads from the database when it is called."""

    def __init__(self, session: Session, pack: Pack, version: PackVersion) -> None:
        self.session = session
        self.pack = pack
        self.version = version

    @property
    def pack_version_id(self) -> int:
        return self.version.pack_version_id

    # --- items and their labels

    def keys(self, item_ids: Iterable[int | None]) -> dict[int, str]:
        """The item key of each item id."""
        wanted = {item_id for item_id in item_ids if item_id is not None}
        if not wanted:
            return {}
        rows = self.session.execute(select(Item.item_id, Item.item_key).where(Item.item_id.in_(wanted)))
        return {item_id: key for item_id, key in rows}

    def item_id(self, key: str) -> int | None:
        """The id of the pack's item with this key, or None when the pack has no such item."""
        return self.session.scalar(select(Item.item_id).where(Item.pack_id == self.pack.pack_id, Item.item_key == key))

    def word_keys(self, keys: Collection[str]) -> set[str]:
        """The keys, out of these, of the pack's words, senses and chunks."""
        if not keys:
            return set()
        rows = self.session.scalars(
            select(Item.item_key).where(Item.pack_id == self.pack.pack_id, Item.item_key.in_(keys), Item.kind.in_(WORD_KINDS))
        )
        return set(rows)

    def labels(self, item_ids: Iterable[int]) -> dict[int, ItemLabel]:
        """The label of each item that the version describes. Items it does not describe are left out."""
        wanted = set(item_ids)
        if not wanted:
            return {}
        items = self.session.execute(select(Item.item_id, Item.item_key, Item.kind).where(Item.item_id.in_(wanted))).all()
        by_kind: dict[str, dict[int, str]] = defaultdict(dict)
        for item_id, key, kind in items:
            by_kind[kind][item_id] = key
        labels: dict[int, ItemLabel] = {}
        for kind, keys in by_kind.items():
            for item_id, (tl, en) in self._words(kind, keys.keys()).items():
                labels[item_id] = ItemLabel(keys[item_id], kind, tl, en)
        return labels

    def _words(self, kind: str, item_ids: Collection[int]) -> dict[int, tuple[str, str]]:
        """The course-language and English words of items of one kind, by item id."""
        pv = self.pack_version_id
        match kind:
            case "lexeme":
                lemmas = self._pairs(select(Lexeme.item_id, Lexeme.lemma).where(Lexeme.pack_version_id == pv, Lexeme.item_id.in_(item_ids)))
                glosses = self._first_glosses(lemmas.keys())
                return {item_id: (lemma, glosses.get(item_id, lemma)) for item_id, lemma in lemmas.items()}
            case "sense":
                rows = self.session.execute(
                    select(Sense.item_id, Lexeme.lemma, Sense.gloss_en)
                    .join(Lexeme, (Lexeme.pack_version_id == Sense.pack_version_id) & (Lexeme.item_id == Sense.lexeme_item_id))
                    .where(Sense.pack_version_id == pv, Sense.item_id.in_(item_ids))
                )
                return {item_id: (lemma, gloss) for item_id, lemma, gloss in rows}
            case "chunk":
                return self._both(
                    select(Chunk.item_id, Chunk.text_tl, Chunk.gloss_en).where(Chunk.pack_version_id == pv, Chunk.item_id.in_(item_ids))
                )
            case "grammar_point":
                return self._both(
                    select(GrammarPoint.item_id, GrammarPoint.title_tl, GrammarPoint.title_en).where(
                        GrammarPoint.pack_version_id == pv, GrammarPoint.item_id.in_(item_ids)
                    )
                )
            case "rule":
                return self._both(
                    select(Rule.item_id, Rule.title_tl, Rule.title_en).where(Rule.pack_version_id == pv, Rule.item_id.in_(item_ids))
                )
            case "rule_step":
                rows = self.session.execute(
                    select(RuleStep.item_id, RuleStep.question_tl, RuleStep.question_en).where(
                        RuleStep.pack_version_id == pv, RuleStep.item_id.in_(item_ids)
                    )
                )
                return {item_id: (tl or en, en) for item_id, tl, en in rows}
            case "sound":
                return self._both(
                    select(Sound.item_id, Sound.ipa, Sound.name_en).where(Sound.pack_version_id == pv, Sound.item_id.in_(item_ids))
                )
            case "sound_contrast":
                return self._contrast_words(item_ids)
            case "can_do":
                rows = self.session.execute(
                    select(CanDo.item_id, CanDo.descriptor_tl, CanDo.descriptor_en).where(
                        CanDo.pack_version_id == pv, CanDo.item_id.in_(item_ids)
                    )
                )
                return {item_id: (tl or en, en) for item_id, tl, en in rows}
            case "course_node":
                return self._both(
                    select(CourseNode.item_id, CourseNode.title_tl, CourseNode.title_en).where(
                        CourseNode.pack_version_id == pv, CourseNode.item_id.in_(item_ids)
                    )
                )
            case "scenario":
                return self._both(
                    select(Scenario.item_id, Scenario.title_tl, Scenario.title_en).where(
                        Scenario.pack_version_id == pv, Scenario.item_id.in_(item_ids)
                    )
                )
            case _:
                # An activity has no words of its own to show.
                return {}

    def _pairs(self, query: Select[int, str]) -> dict[int, str]:
        return {item_id: value for item_id, value in self.session.execute(query)}

    def _both(self, query: Select[int, str, str]) -> dict[int, tuple[str, str]]:
        return {item_id: (tl, en) for item_id, tl, en in self.session.execute(query)}

    def _first_glosses(self, lexeme_ids: Collection[int]) -> dict[int, str]:
        """The English gloss of the first sense of each lexeme."""
        rows = self.session.execute(
            select(Sense.lexeme_item_id, Sense.gloss_en)
            .where(Sense.pack_version_id == self.pack_version_id, Sense.lexeme_item_id.in_(lexeme_ids))
            .order_by(Sense.lexeme_item_id, Sense.sense_no)
        )
        glosses: dict[int, str] = {}
        for lexeme_id, gloss in rows:
            glosses.setdefault(lexeme_id, gloss)
        return glosses

    def _contrast_words(self, item_ids: Collection[int]) -> dict[int, tuple[str, str]]:
        pv = self.pack_version_id
        contrasts = self.session.scalars(
            select(SoundContrast).where(SoundContrast.pack_version_id == pv, SoundContrast.item_id.in_(item_ids))
        ).all()
        sound_ids = {c.sound_a_item_id for c in contrasts} | {c.sound_b_item_id for c in contrasts}
        sounds = {
            s.item_id: s for s in self.session.scalars(select(Sound).where(Sound.pack_version_id == pv, Sound.item_id.in_(sound_ids)))
        }
        return {
            c.item_id: (
                f"{sounds[c.sound_a_item_id].ipa} / {sounds[c.sound_b_item_id].ipa}",
                f"{sounds[c.sound_a_item_id].name_en} / {sounds[c.sound_b_item_id].name_en}",
            )
            for c in contrasts
        }

    # --- rule cards

    def rule_card(self, key: str) -> RuleCardRows | None:
        """The rule card of the grammar point with this key, or None when the version has no grammar point with it.
        A key of another kind of item, such as a word or a rule, has no rule card."""
        pv = self.pack_version_id
        point = self.session.scalar(
            select(GrammarPoint)
            .join(Item, Item.item_id == GrammarPoint.item_id)
            .where(
                GrammarPoint.pack_version_id == pv, Item.pack_id == self.pack.pack_id, Item.item_key == key, Item.kind == "grammar_point"
            )
        )
        if point is None:
            return None
        explanations = self.session.scalars(
            select(Explanation).where(Explanation.pack_version_id == pv, Explanation.grammar_item_id == point.item_id)
        ).all()
        rules = self.session.scalars(
            select(Rule)
            .join(Item, Item.item_id == Rule.item_id)
            .where(Rule.pack_version_id == pv, Rule.grammar_item_id == point.item_id)
            .order_by(Item.item_key)
        ).all()
        rule_ids = [rule.item_id for rule in rules]
        steps = self.session.scalars(
            select(RuleStep)
            .where(RuleStep.pack_version_id == pv, RuleStep.rule_item_id.in_(rule_ids))
            .order_by(RuleStep.rule_item_id, RuleStep.position)
        ).all()
        step_ids = [step.item_id for step in steps]
        outcomes = self.session.scalars(
            select(RuleStepOutcome)
            .where(RuleStepOutcome.pack_version_id == pv, RuleStepOutcome.step_item_id.in_(step_ids))
            .order_by(RuleStepOutcome.step_item_id, RuleStepOutcome.outcome_no)
        ).all()
        examples = self.session.scalars(
            select(RuleExample)
            .where(RuleExample.pack_version_id == pv, RuleExample.rule_item_id.in_(rule_ids))
            .order_by(RuleExample.rule_item_id, RuleExample.example_no)
        ).all()
        exceptions = self.session.scalars(
            select(RuleException)
            .where(RuleException.pack_version_id == pv, RuleException.rule_item_id.in_(rule_ids))
            .order_by(RuleException.rule_item_id, RuleException.exception_no)
        ).all()
        # The steps that outcomes and examples refer to are looked up as well, in case one is a step of another rule.
        linked_steps = [outcome.next_step_item_id for outcome in outcomes] + [example.step_item_id for example in examples]
        words = [exception.lexeme_item_id for exception in exceptions]
        keys = self.keys([point.item_id, *rule_ids, *step_ids, *linked_steps, *words])
        return RuleCardRows(point, list(explanations), list(rules), list(steps), list(outcomes), list(examples), list(exceptions), keys)

    # --- the course tree

    def nodes(self) -> list[CourseNode]:
        """The course nodes of the version, in position order."""
        return list(
            self.session.scalars(
                select(CourseNode)
                .where(CourseNode.pack_version_id == self.pack_version_id)
                .order_by(CourseNode.position, CourseNode.item_id)
            )
        )

    def node(self, key: str, node_types: Collection[str]) -> CourseNode | None:
        """The course node with this key, when it is in the version and has one of the node types."""
        return self.session.scalar(
            select(CourseNode)
            .join(Item, Item.item_id == CourseNode.item_id)
            .where(
                CourseNode.pack_version_id == self.pack_version_id,
                Item.pack_id == self.pack.pack_id,
                Item.item_key == key,
                CourseNode.node_type.in_(node_types),
            )
        )

    def nodes_by_id(self, item_ids: Iterable[int | None]) -> dict[int, CourseNode]:
        wanted = {item_id for item_id in item_ids if item_id is not None}
        if not wanted:
            return {}
        rows = self.session.scalars(
            select(CourseNode).where(CourseNode.pack_version_id == self.pack_version_id, CourseNode.item_id.in_(wanted))
        )
        return {node.item_id: node for node in rows}

    def can_dos(self, node_id: int) -> list[tuple[str, CanDo]]:
        """The can-do descriptors a course node is aimed at, with their keys, in key order."""
        rows = self.session.execute(
            select(Item.item_key, CanDo)
            .join(NodeCanDo, (NodeCanDo.pack_version_id == CanDo.pack_version_id) & (NodeCanDo.can_do_item_id == CanDo.item_id))
            .join(Item, Item.item_id == CanDo.item_id)
            .where(NodeCanDo.pack_version_id == self.pack_version_id, NodeCanDo.node_item_id == node_id)
            .order_by(Item.item_key)
        )
        return [(key, can_do) for key, can_do in rows]

    # --- lessons

    def lesson(self, lesson_id: int) -> Lesson | None:
        return self.session.get(Lesson, (self.pack_version_id, lesson_id))

    def lesson_items(self, lesson_ids: Collection[int]) -> list[LessonItem]:
        """The items linked to the lessons, in lesson file order within each relation."""
        return list(
            self.session.scalars(
                select(LessonItem)
                .where(LessonItem.pack_version_id == self.pack_version_id, LessonItem.lesson_item_id.in_(lesson_ids))
                .order_by(LessonItem.lesson_item_id, LessonItem.relation, LessonItem.position)
            )
        )

    def lesson_returns(self, lesson_ids: Collection[int]) -> list[LessonReturn]:
        return list(
            self.session.scalars(
                select(LessonReturn).where(
                    LessonReturn.pack_version_id == self.pack_version_id, LessonReturn.lesson_item_id.in_(lesson_ids)
                )
            )
        )

    def lessons_teaching(self, item_ids: Collection[int]) -> dict[int, list[int]]:
        """The lessons that teach each item, by item id. An item that no lesson teaches is left out."""
        if not item_ids:
            return {}
        rows = self.session.execute(
            select(LessonItem.item_id, LessonItem.lesson_item_id).where(
                LessonItem.pack_version_id == self.pack_version_id, LessonItem.relation == "teaches", LessonItem.item_id.in_(item_ids)
            )
        )
        found: dict[int, list[int]] = defaultdict(list)
        for item_id, lesson_id in rows:
            found[item_id].append(lesson_id)
        return found

    def activities(self, lesson_id: int) -> list[Activity]:
        """The lesson's activities, in lesson order."""
        return list(
            self.session.scalars(
                select(Activity)
                .where(Activity.pack_version_id == self.pack_version_id, Activity.lesson_item_id == lesson_id)
                .order_by(Activity.position)
            )
        )

    def activity_uses(self, activity_ids: Collection[int]) -> list[ActivityUse]:
        if not activity_ids:
            return []
        return list(
            self.session.scalars(
                select(ActivityUse).where(
                    ActivityUse.pack_version_id == self.pack_version_id, ActivityUse.activity_item_id.in_(activity_ids)
                )
            )
        )

    def other_forms(self, activity_id: int) -> set[str]:
        """The forms of the words and chunks that the activity uses, for the answer checker (story E06-012), and the
        other article of each noun among them (story E03-009). The answer checker treats a typed answer that is one of
        these forms, and is not accepted, as wrong, even when it is a typo away from an accepted answer. The pack
        builder gives the checker the same forms in a pack's answer tests."""
        item_ids = {use.item_id for use in self.activity_uses([activity_id])}
        return self.forms_of(item_ids) | self.article_forms(item_ids)

    def forms_of(self, item_ids: Iterable[int]) -> set[str]:
        """The lemma and the inflected forms of each word, of each variety, and the text of each chunk. A form that the
        pack marks as not existing has no text and is left out. Other items have no forms."""
        wanted = set(item_ids)
        if not wanted:
            return set()
        pv = self.pack_version_id
        lemmas = select(Lexeme.lemma).where(Lexeme.pack_version_id == pv, Lexeme.item_id.in_(wanted))
        forms = select(Form.form).where(Form.pack_version_id == pv, Form.lexeme_item_id.in_(wanted), Form.form.is_not(None))
        chunks = select(Chunk.text_tl).where(Chunk.pack_version_id == pv, Chunk.item_id.in_(wanted))
        return {text for query in (lemmas, forms, chunks) for text in self.session.scalars(query) if text}

    def definite_articles(self) -> DefiniteArticles | None:
        """The definite articles of the version (definite_articles in pack.yaml), or None when it has none."""
        rows = self.session.execute(
            select(DefiniteArticle.feature, DefiniteArticle.value, DefiniteArticle.article).where(
                DefiniteArticle.pack_version_id == self.pack_version_id
            )
        )
        return DefiniteArticles.from_rows((feature, value, article) for feature, value, article in rows)

    def gender_articles(self) -> frozenset[str]:
        """The definite articles of a gender in the version, for the error classes of franca.checking
        (GapContext.gender_articles). A version with no articles has none."""
        articles = self.definite_articles()
        return frozenset() if articles is None else articles.gender_articles

    def article_forms(self, item_ids: Iterable[int]) -> set[str]:
        """The other article of each noun among the items, on its own and with the noun's lemma and plural forms, by the
        rules in franca/catalogue/articles.py. Other items, and the nouns of a version with no articles, have none."""
        wanted = set(item_ids)
        articles = self.definite_articles() if wanted else None
        if articles is None:
            return set()
        pv = self.pack_version_id
        lemmas = self._pairs(
            select(Lexeme.item_id, Lexeme.lemma).where(Lexeme.pack_version_id == pv, Lexeme.item_id.in_(wanted), Lexeme.upos == "NOUN")
        )
        genders: dict[int, set[str]] = defaultdict(set)
        for lexeme_id, gender in self.session.execute(
            select(LexemeFeature.lexeme_item_id, LexemeFeature.value).where(
                LexemeFeature.pack_version_id == pv, LexemeFeature.lexeme_item_id.in_(lemmas.keys()), LexemeFeature.feature == GENDER
            )
        ):
            genders[lexeme_id].add(gender)
        plurals: dict[int, set[str]] = defaultdict(set)
        for lexeme_id, form, ud_feats in self.session.execute(
            select(Form.lexeme_item_id, Form.form, ParadigmCell.ud_feats)
            .join(ParadigmCell, (ParadigmCell.pack_version_id == Form.pack_version_id) & (ParadigmCell.cell_key == Form.cell_key))
            .where(Form.pack_version_id == pv, Form.lexeme_item_id.in_(genders.keys()), Form.form.is_not(None))
        ):
            if form and is_plural_cell(ud_feats):
                plurals[lexeme_id].add(form)
        return {form for lexeme_id, lemma in lemmas.items() for form in articles.other_forms(genders[lexeme_id], lemma, plurals[lexeme_id])}

    # --- media

    def media(self, hashes: Iterable[str | None]) -> dict[str, MediaAsset]:
        wanted = {sha256 for sha256 in hashes if sha256 is not None}
        if not wanted:
            return {}
        return {asset.sha256: asset for asset in self.session.scalars(select(MediaAsset).where(MediaAsset.sha256.in_(wanted)))}

    def speakers(self, keys: Iterable[str]) -> dict[str, SpeakerInfo]:
        wanted = set(keys)
        if not wanted:
            return {}
        rows = self.session.execute(
            select(Speaker, Variety)
            .join(Variety, Variety.variety_id == Speaker.variety_id)
            .where(Speaker.pack_version_id == self.pack_version_id, Speaker.speaker_key.in_(wanted))
        )
        return {
            speaker.speaker_key: SpeakerInfo(speaker.speaker_key, speaker.display_name, variety.code, variety.name_en, speaker.voice_kind)
            for speaker, variety in rows
        }

    def transcripts(self, hashes: Collection[str]) -> dict[str, list[TranscriptLine]]:
        """The transcript lines of each recording, in order."""
        if not hashes:
            return {}
        rows = self.session.scalars(
            select(TranscriptLine)
            .where(TranscriptLine.pack_version_id == self.pack_version_id, TranscriptLine.media_sha256.in_(hashes))
            .order_by(TranscriptLine.media_sha256, TranscriptLine.line_no)
        )
        found: dict[str, list[TranscriptLine]] = defaultdict(list)
        for line in rows:
            found[line.media_sha256].append(line)
        return found

    def words_of_lines(self, hashes: Collection[str]) -> dict[tuple[str, int], list[AlignmentToken]]:
        """The timed words of each transcript line, by recording and line number, in order."""
        if not hashes:
            return {}
        rows = self.session.scalars(
            select(AlignmentToken)
            .where(AlignmentToken.pack_version_id == self.pack_version_id, AlignmentToken.media_sha256.in_(hashes))
            .order_by(AlignmentToken.media_sha256, AlignmentToken.line_no, AlignmentToken.token_no)
        )
        found: dict[tuple[str, int], list[AlignmentToken]] = defaultdict(list)
        for token in rows:
            found[(token.media_sha256, token.line_no)].append(token)
        return found

    def word_media(self, item_id: int) -> WordMedia:
        """The first picture of the word's first sense, and its first recording, for a retrieval card."""
        pv = self.pack_version_id
        picture = self.session.scalar(
            select(Picture)
            .join(Sense, (Sense.pack_version_id == Picture.pack_version_id) & (Sense.item_id == Picture.sense_item_id))
            .where(Picture.pack_version_id == pv, Sense.lexeme_item_id == item_id)
            .order_by(Sense.sense_no, Picture.image_sha256)
            .limit(1)
        )
        recording = self.session.scalar(
            select(Pronunciation)
            .where(Pronunciation.pack_version_id == pv, Pronunciation.item_id == item_id, Pronunciation.audio_sha256.is_not(None))
            .order_by(Pronunciation.pronunciation_no)
            .limit(1)
        )
        speaker = None
        if recording is not None and recording.speaker_key is not None:
            speaker = self.speakers([recording.speaker_key]).get(recording.speaker_key)
        return WordMedia(picture, recording, speaker)

    def cue_words(self, item_id: int) -> tuple[str, str] | None:
        """The course-language word and its English for a retrieval card: a lexeme's lemma and the gloss of its first
        sense, or a chunk's text and gloss."""
        words = self._words("lexeme", [item_id]) or self._words("chunk", [item_id])
        return words.get(item_id)
