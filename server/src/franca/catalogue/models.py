"""SQLAlchemy models of the catalogue tables in contracts/db/tables.sql.

The tables are made by the Alembic migrations in franca.platform, not from these models, so the models have the columns,
primary keys and foreign keys. CHECK and UNIQUE constraints, indexes and triggers are in the schema only. Each model is compared
with the migrated database in tests/catalogue/test_models.py.

The classes are named after their tables without the catalogue_ prefix and the _v suffix. A table ending in _v has
pack content for one pack version, and its primary key starts with pack_version_id. Columns that hold 0 or 1 are
mapped as bool. Times are kept as the ISO 8601 text that the database checks (2026-11-11T08:30:00.000Z).
"""

from typing import Any

from sqlalchemy import JSON, Boolean, ForeignKeyConstraint, text
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

# JSON null and SQL NULL are the same here: an activity with no payload has NULL in the column.
_JSON = JSON(none_as_null=True)


class CatalogueBase(DeclarativeBase):
    """The base class of the catalogue models. Its metadata is not used to make tables."""


class Licence(CatalogueBase):
    """A licence that a media file can have. Reference data, loaded by a migration."""

    __tablename__ = "catalogue_licence"

    licence_code: Mapped[str] = mapped_column(primary_key=True)
    name: Mapped[str]
    url: Mapped[str | None]
    shareable: Mapped[bool] = mapped_column(Boolean)


class ActivityType(CatalogueBase):
    """A type of activity, with its strand and the kind of response the learner gives. Reference data, loaded by a
    migration."""

    __tablename__ = "catalogue_activity_type"

    activity_type: Mapped[str] = mapped_column(primary_key=True)
    name_en: Mapped[str]
    strand: Mapped[str]
    response: Mapped[str]
    needs_microphone: Mapped[bool] = mapped_column(Boolean, server_default=text("0"))
    needs_handwriting: Mapped[bool] = mapped_column(Boolean, server_default=text("0"))
    auto_graded: Mapped[bool] = mapped_column(Boolean, server_default=text("0"))
    game: Mapped[bool] = mapped_column(Boolean, server_default=text("0"))


class UiElement(CatalogueBase):
    """Interface element keys. The name that is shown is taken from the pack (catalogue_element_name_v). name_en is used
    where the pack has no name, and for the English layer."""

    __tablename__ = "catalogue_ui_element"

    element_key: Mapped[str] = mapped_column(primary_key=True)
    name_en: Mapped[str]
    description: Mapped[str]


class ItemKind(CatalogueBase):
    """What kind of thing an item is, which says which content table describes it. A pack's own item types (the middle
    part of an item key) are mapped onto these."""

    __tablename__ = "catalogue_item_kind"

    kind: Mapped[str] = mapped_column(primary_key=True)
    description: Mapped[str]


class ErrorType(CatalogueBase):
    """A type of error that the answer checker names. Reference data, loaded by a migration."""

    __tablename__ = "catalogue_error_type"

    error_type: Mapped[str] = mapped_column(primary_key=True)
    name_en: Mapped[str]


class Pack(CatalogueBase):
    """A language pack. The row is kept across pack versions."""

    __tablename__ = "catalogue_pack"

    pack_id: Mapped[int] = mapped_column(primary_key=True)
    language: Mapped[str]
    name_en: Mapped[str]
    script: Mapped[str]
    direction: Mapped[str]
    created_at: Mapped[str]


class Variety(CatalogueBase):
    """A variety of the pack's language, such as a regional standard. The row is kept across pack versions."""

    __tablename__ = "catalogue_variety"
    __table_args__ = (ForeignKeyConstraint(["pack_id"], ["catalogue_pack.pack_id"]),)

    variety_id: Mapped[int] = mapped_column(primary_key=True)
    pack_id: Mapped[int]
    code: Mapped[str]
    name_en: Mapped[str]
    productive: Mapped[bool] = mapped_column(Boolean)
    receptive_from: Mapped[str | None]


class PackVersion(CatalogueBase):
    """One imported version of a pack. Its content rows (the tables ending in _v) can be added or changed only while its
    status is importing."""

    __tablename__ = "catalogue_pack_version"
    __table_args__ = (ForeignKeyConstraint(["pack_id"], ["catalogue_pack.pack_id"]),)

    pack_version_id: Mapped[int] = mapped_column(primary_key=True)
    pack_id: Mapped[int]
    version: Mapped[str]
    content_sha256: Mapped[str]
    signature: Mapped[bytes]
    distribution: Mapped[str]
    status: Mapped[str] = mapped_column(server_default=text("'importing'"))
    built_at: Mapped[str]
    imported_at: Mapped[str]
    activated_at: Mapped[str | None]
    retired_at: Mapped[str | None]


class Item(CatalogueBase):
    """One row per item key. Rows are added on import and are not deleted, because learner data is linked to item_id.
    Whether an item is in the active version is worked out from the content tables (view catalogue_item_live), so a
    rollback needs no change here."""

    __tablename__ = "catalogue_item"
    __table_args__ = (
        ForeignKeyConstraint(["pack_id"], ["catalogue_pack.pack_id"]),
        ForeignKeyConstraint(["kind"], ["catalogue_item_kind.kind"]),
    )

    item_id: Mapped[int] = mapped_column(primary_key=True)
    pack_id: Mapped[int]
    item_key: Mapped[str]
    kind: Mapped[str]


class MediaAsset(CatalogueBase):
    """Media files are stored on disk by hash (media/ab/cd/<sha256>), not in the database. One asset row can be used by
    several pack versions and by the library."""

    __tablename__ = "catalogue_media_asset"
    __table_args__ = (ForeignKeyConstraint(["licence_code"], ["catalogue_licence.licence_code"]),)

    sha256: Mapped[str] = mapped_column(primary_key=True)
    mime: Mapped[str]
    byte_size: Mapped[int]
    duration_ms: Mapped[int | None]
    width: Mapped[int | None]
    height: Mapped[int | None]
    licence_code: Mapped[str]
    rights_scope: Mapped[str]
    attribution: Mapped[str | None]
    source_url: Mapped[str | None]
    synthetic_voice: Mapped[bool] = mapped_column(Boolean, server_default=text("0"))
    added_at: Mapped[str]


class CourseConfig(CatalogueBase):
    """Course settings (contracts/pack/course-config.schema.json)."""

    __tablename__ = "catalogue_course_config_v"
    __table_args__ = (ForeignKeyConstraint(["pack_version_id"], ["catalogue_pack_version.pack_version_id"], ondelete="CASCADE"),)

    pack_version_id: Mapped[int] = mapped_column(primary_key=True)
    bridge_min: Mapped[int]
    bridge_max: Mapped[int]
    bridge_max_seconds: Mapped[int]
    recall_below: Mapped[float]
    lapses_in_30_days: Mapped[int]
    warmup_skip_within_hours: Mapped[int]
    offer_review_first_above: Mapped[int]
    warmup_target_seconds: Mapped[int]
    warmup_limit_seconds: Mapped[int]
    reminders_max: Mapped[int]
    reminder_seconds: Mapped[int]
    fewer_new_above: Mapped[float]
    no_new_lesson_above: Mapped[float]
    new_items_factor_when_reduced: Mapped[float]
    mix_recall_low: Mapped[float]
    mix_recall_high: Mapped[float]
    mix_skip_above: Mapped[float]
    mix_skip_within_hours: Mapped[int]
    mix_updates_per_item_per_day: Mapped[int]
    mix_recognition_only_on_failure: Mapped[bool] = mapped_column(Boolean)


class PreteachLimit(CatalogueBase):
    """The most items a lesson at a level teaches before the input, from course-config.yaml."""

    __tablename__ = "catalogue_preteach_limit_v"
    __table_args__ = (ForeignKeyConstraint(["pack_version_id"], ["catalogue_pack_version.pack_version_id"], ondelete="CASCADE"),)

    pack_version_id: Mapped[int] = mapped_column(primary_key=True)
    level: Mapped[str] = mapped_column(primary_key=True)
    max_items: Mapped[int]


class ListeningRule(CatalogueBase):
    """The listening stages for one level, from course-config.yaml."""

    __tablename__ = "catalogue_listening_rule_v"
    __table_args__ = (ForeignKeyConstraint(["pack_version_id"], ["catalogue_pack_version.pack_version_id"], ondelete="CASCADE"),)

    pack_version_id: Mapped[int] = mapped_column(primary_key=True)
    level: Mapped[str] = mapped_column(primary_key=True)
    listens_without_text: Mapped[int]
    extra_listen_offered: Mapped[bool] = mapped_column(Boolean, server_default=text("0"))
    transliteration_listen: Mapped[bool] = mapped_column(Boolean, server_default=text("0"))
    transcript_from: Mapped[int]
    highlight_words: Mapped[bool] = mapped_column(Boolean, server_default=text("0"))
    english_from: Mapped[int]
    english_mode: Mapped[str]
    slower_speed: Mapped[bool] = mapped_column(Boolean, server_default=text("1"))


class ElementName(CatalogueBase):
    """Interface names and strings in the pack's language (ui.yaml)."""

    __tablename__ = "catalogue_element_name_v"
    __table_args__ = (
        ForeignKeyConstraint(["pack_version_id"], ["catalogue_pack_version.pack_version_id"], ondelete="CASCADE"),
        ForeignKeyConstraint(["element_key"], ["catalogue_ui_element.element_key"]),
    )

    pack_version_id: Mapped[int] = mapped_column(primary_key=True)
    element_key: Mapped[str] = mapped_column(primary_key=True)
    name_tl: Mapped[str]


class UiString(CatalogueBase):
    """An interface message in the pack's language, in ICU MessageFormat, from ui.yaml."""

    __tablename__ = "catalogue_ui_string_v"
    __table_args__ = (ForeignKeyConstraint(["pack_version_id"], ["catalogue_pack_version.pack_version_id"], ondelete="CASCADE"),)

    pack_version_id: Mapped[int] = mapped_column(primary_key=True)
    string_key: Mapped[str] = mapped_column(primary_key=True)
    message_icu: Mapped[str]


class Glossary(CatalogueBase):
    """A grammar term in the pack's language with its English and an explanation, from ui.yaml."""

    __tablename__ = "catalogue_glossary_v"
    __table_args__ = (ForeignKeyConstraint(["pack_version_id"], ["catalogue_pack_version.pack_version_id"], ondelete="CASCADE"),)

    pack_version_id: Mapped[int] = mapped_column(primary_key=True)
    term_key: Mapped[str] = mapped_column(primary_key=True)
    term_tl: Mapped[str]
    term_en: Mapped[str]
    explanation_en: Mapped[str]
    explanation_tl: Mapped[str | None]


class CourseNode(CatalogueBase):
    """Course tree: level, stage, unit, lesson and domain module nodes."""

    __tablename__ = "catalogue_course_node_v"
    __table_args__ = (
        ForeignKeyConstraint(["pack_version_id"], ["catalogue_pack_version.pack_version_id"], ondelete="CASCADE"),
        ForeignKeyConstraint(["item_id"], ["catalogue_item.item_id"]),
        ForeignKeyConstraint(
            ["pack_version_id", "parent_item_id"], ["catalogue_course_node_v.pack_version_id", "catalogue_course_node_v.item_id"]
        ),
    )

    pack_version_id: Mapped[int] = mapped_column(primary_key=True)
    item_id: Mapped[int] = mapped_column(primary_key=True)
    parent_item_id: Mapped[int | None]
    node_type: Mapped[str]
    position: Mapped[int]
    level: Mapped[str | None]
    title_tl: Mapped[str]
    title_en: Mapped[str]
    estimated_minutes: Mapped[int | None]
    lesson_role: Mapped[str | None]


class Lesson(CatalogueBase):
    """Lesson-only fields (contracts/pack/lesson.schema.json)."""

    __tablename__ = "catalogue_lesson_v"
    __table_args__ = (
        ForeignKeyConstraint(
            ["pack_version_id", "item_id"],
            ["catalogue_course_node_v.pack_version_id", "catalogue_course_node_v.item_id"],
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["pack_version_id", "recap_of_item_id"], ["catalogue_course_node_v.pack_version_id", "catalogue_course_node_v.item_id"]
        ),
    )

    pack_version_id: Mapped[int] = mapped_column(primary_key=True)
    item_id: Mapped[int] = mapped_column(primary_key=True)
    recap_of_item_id: Mapped[int | None]
    prediction_tl: Mapped[str | None]
    prediction_en: Mapped[str | None]
    prediction_multiple: Mapped[bool | None] = mapped_column(Boolean)


class PredictionOption(CatalogueBase):
    """One option of the guess at the start of a lesson's warm-up."""

    __tablename__ = "catalogue_prediction_option_v"
    __table_args__ = (
        ForeignKeyConstraint(
            ["pack_version_id", "lesson_item_id"], ["catalogue_lesson_v.pack_version_id", "catalogue_lesson_v.item_id"], ondelete="CASCADE"
        ),
    )

    pack_version_id: Mapped[int] = mapped_column(primary_key=True)
    lesson_item_id: Mapped[int] = mapped_column(primary_key=True)
    option_no: Mapped[int] = mapped_column(primary_key=True)
    text_tl: Mapped[str]
    text_en: Mapped[str | None]
    is_answer: Mapped[bool] = mapped_column(Boolean)
    feedback_tl: Mapped[str | None]
    feedback_en: Mapped[str | None]


class LessonReturn(CatalogueBase):
    """A lesson or unit where the content of a lesson comes back."""

    __tablename__ = "catalogue_lesson_return_v"
    __table_args__ = (
        ForeignKeyConstraint(
            ["pack_version_id", "lesson_item_id"], ["catalogue_lesson_v.pack_version_id", "catalogue_lesson_v.item_id"], ondelete="CASCADE"
        ),
        ForeignKeyConstraint(
            ["pack_version_id", "node_item_id"], ["catalogue_course_node_v.pack_version_id", "catalogue_course_node_v.item_id"]
        ),
    )

    pack_version_id: Mapped[int] = mapped_column(primary_key=True)
    lesson_item_id: Mapped[int] = mapped_column(primary_key=True)
    node_item_id: Mapped[int] = mapped_column(primary_key=True)


class LessonItem(CatalogueBase):
    """The items linked to a lesson, by role: taught, taught before the input (preteach), built on, or shown without
    being taught (exposure_only)."""

    __tablename__ = "catalogue_lesson_item_v"
    __table_args__ = (
        ForeignKeyConstraint(["item_id"], ["catalogue_item.item_id"]),
        ForeignKeyConstraint(
            ["pack_version_id", "lesson_item_id"], ["catalogue_lesson_v.pack_version_id", "catalogue_lesson_v.item_id"], ondelete="CASCADE"
        ),
        ForeignKeyConstraint(
            ["pack_version_id", "taught_in_item_id"], ["catalogue_course_node_v.pack_version_id", "catalogue_course_node_v.item_id"]
        ),
    )

    pack_version_id: Mapped[int] = mapped_column(primary_key=True)
    lesson_item_id: Mapped[int] = mapped_column(primary_key=True)
    item_id: Mapped[int] = mapped_column(primary_key=True)
    relation: Mapped[str]
    weight: Mapped[str | None]
    position: Mapped[int]
    taught_in_item_id: Mapped[int | None]
    prompt_target: Mapped[str | None]
    prompt_transliteration: Mapped[str | None]
    prompt_cue_en: Mapped[str | None]


class Activity(CatalogueBase):
    """Activities. Fields that differ by activity type are in payload, checked against the pack JSON Schema at build
    time and not used in SQL conditions (see the data model document)."""

    __tablename__ = "catalogue_activity_v"
    __table_args__ = (
        ForeignKeyConstraint(["pack_version_id"], ["catalogue_pack_version.pack_version_id"], ondelete="CASCADE"),
        ForeignKeyConstraint(["item_id"], ["catalogue_item.item_id"]),
        ForeignKeyConstraint(["activity_type"], ["catalogue_activity_type.activity_type"]),
        ForeignKeyConstraint(["grammar_item_id"], ["catalogue_item.item_id"]),
        ForeignKeyConstraint(["media_sha256"], ["catalogue_media_asset.sha256"]),
        ForeignKeyConstraint(["pack_version_id", "lesson_item_id"], ["catalogue_lesson_v.pack_version_id", "catalogue_lesson_v.item_id"]),
    )

    pack_version_id: Mapped[int] = mapped_column(primary_key=True)
    item_id: Mapped[int] = mapped_column(primary_key=True)
    lesson_item_id: Mapped[int | None]
    step: Mapped[str | None]
    position: Mapped[int]
    activity_type: Mapped[str]
    purpose: Mapped[str]
    grammar_item_id: Mapped[int | None]
    media_sha256: Mapped[str | None]
    prompt_tl: Mapped[str | None]
    prompt_en: Mapped[str | None]
    payload: Mapped[dict[str, Any] | None] = mapped_column(_JSON)


class ActivityUse(CatalogueBase):
    """Items used in an activity, and which of them the learner has to produce."""

    __tablename__ = "catalogue_activity_use_v"
    __table_args__ = (
        ForeignKeyConstraint(["item_id"], ["catalogue_item.item_id"]),
        ForeignKeyConstraint(
            ["pack_version_id", "activity_item_id"],
            ["catalogue_activity_v.pack_version_id", "catalogue_activity_v.item_id"],
            ondelete="CASCADE",
        ),
    )

    pack_version_id: Mapped[int] = mapped_column(primary_key=True)
    activity_item_id: Mapped[int] = mapped_column(primary_key=True)
    item_id: Mapped[int] = mapped_column(primary_key=True)
    production_target: Mapped[bool] = mapped_column(Boolean, server_default=text("0"))


class AcceptedAnswer(CatalogueBase):
    """An accepted answer for one gap (slot) of an activity, for all varieties or for one."""

    __tablename__ = "catalogue_accepted_answer_v"
    __table_args__ = (
        ForeignKeyConstraint(["variety_id"], ["catalogue_variety.variety_id"]),
        ForeignKeyConstraint(
            ["pack_version_id", "activity_item_id"],
            ["catalogue_activity_v.pack_version_id", "catalogue_activity_v.item_id"],
            ondelete="CASCADE",
        ),
    )

    pack_version_id: Mapped[int] = mapped_column(primary_key=True)
    activity_item_id: Mapped[int] = mapped_column(primary_key=True)
    slot: Mapped[int] = mapped_column(primary_key=True, server_default=text("0"))
    answer_no: Mapped[int] = mapped_column(primary_key=True)
    answer_text: Mapped[str]
    variety_id: Mapped[int | None]
    preferred: Mapped[bool] = mapped_column(Boolean, server_default=text("0"))


class Lexeme(CatalogueBase):
    """Lexicon."""

    __tablename__ = "catalogue_lexeme_v"
    __table_args__ = (
        ForeignKeyConstraint(["pack_version_id"], ["catalogue_pack_version.pack_version_id"], ondelete="CASCADE"),
        ForeignKeyConstraint(["item_id"], ["catalogue_item.item_id"]),
    )

    pack_version_id: Mapped[int] = mapped_column(primary_key=True)
    item_id: Mapped[int] = mapped_column(primary_key=True)
    lemma: Mapped[str]
    upos: Mapped[str]
    frequency_rank: Mapped[int | None]
    level: Mapped[str | None]
    added_for_course: Mapped[bool] = mapped_column(Boolean, server_default=text("0"))
    review_status: Mapped[str] = mapped_column(server_default=text("'draft'"))


class LexemeFeature(CatalogueBase):
    """Grammatical features with Universal Dependencies names, for example Gender=Com. A word that takes both de and het
    has two rows."""

    __tablename__ = "catalogue_lexeme_feature_v"
    __table_args__ = (
        ForeignKeyConstraint(
            ["pack_version_id", "lexeme_item_id"], ["catalogue_lexeme_v.pack_version_id", "catalogue_lexeme_v.item_id"], ondelete="CASCADE"
        ),
    )

    pack_version_id: Mapped[int] = mapped_column(primary_key=True)
    lexeme_item_id: Mapped[int] = mapped_column(primary_key=True)
    feature: Mapped[str] = mapped_column(primary_key=True)
    value: Mapped[str] = mapped_column(primary_key=True)


class DefiniteArticle(CatalogueBase):
    """The definite article of a noun by its gender (feature Gender), or of a plural noun (feature Number, value Plur),
    from definite_articles in pack.yaml (story E03-009)."""

    __tablename__ = "catalogue_definite_article_v"
    __table_args__ = (ForeignKeyConstraint(["pack_version_id"], ["catalogue_pack_version.pack_version_id"], ondelete="CASCADE"),)

    pack_version_id: Mapped[int] = mapped_column(primary_key=True)
    feature: Mapped[str] = mapped_column(primary_key=True)
    value: Mapped[str] = mapped_column(primary_key=True)
    article: Mapped[str]


class Sense(CatalogueBase):
    """One meaning of a lexeme. A sense is an item of its own, with the key <lexeme key>#<sense number>."""

    __tablename__ = "catalogue_sense_v"
    __table_args__ = (
        ForeignKeyConstraint(["item_id"], ["catalogue_item.item_id"]),
        ForeignKeyConstraint(["variety_id"], ["catalogue_variety.variety_id"]),
        ForeignKeyConstraint(
            ["pack_version_id", "lexeme_item_id"], ["catalogue_lexeme_v.pack_version_id", "catalogue_lexeme_v.item_id"], ondelete="CASCADE"
        ),
    )

    pack_version_id: Mapped[int] = mapped_column(primary_key=True)
    item_id: Mapped[int] = mapped_column(primary_key=True)
    lexeme_item_id: Mapped[int]
    sense_no: Mapped[int]
    gloss_en: Mapped[str]
    definition_tl: Mapped[str | None]
    register: Mapped[str] = mapped_column(server_default=text("'neutral'"))
    variety_id: Mapped[int | None]
    level: Mapped[str | None]


class SenseExample(CatalogueBase):
    """An example sentence for a sense, with its English and a recording where there is one."""

    __tablename__ = "catalogue_sense_example_v"
    __table_args__ = (
        ForeignKeyConstraint(["audio_sha256"], ["catalogue_media_asset.sha256"]),
        ForeignKeyConstraint(
            ["pack_version_id", "sense_item_id"], ["catalogue_sense_v.pack_version_id", "catalogue_sense_v.item_id"], ondelete="CASCADE"
        ),
    )

    pack_version_id: Mapped[int] = mapped_column(primary_key=True)
    sense_item_id: Mapped[int] = mapped_column(primary_key=True)
    example_no: Mapped[int] = mapped_column(primary_key=True)
    text_tl: Mapped[str]
    text_en: Mapped[str]
    audio_sha256: Mapped[str | None]


class Picture(CatalogueBase):
    """A picture for a sense, with its text for people who cannot see it."""

    __tablename__ = "catalogue_picture_v"
    __table_args__ = (
        ForeignKeyConstraint(["image_sha256"], ["catalogue_media_asset.sha256"]),
        ForeignKeyConstraint(
            ["pack_version_id", "sense_item_id"], ["catalogue_sense_v.pack_version_id", "catalogue_sense_v.item_id"], ondelete="CASCADE"
        ),
    )

    pack_version_id: Mapped[int] = mapped_column(primary_key=True)
    sense_item_id: Mapped[int] = mapped_column(primary_key=True)
    image_sha256: Mapped[str] = mapped_column(primary_key=True)
    alt_en: Mapped[str]
    alt_tl: Mapped[str | None]


class Deck(CatalogueBase):
    """A word deck from pack.yaml."""

    __tablename__ = "catalogue_deck_v"
    __table_args__ = (ForeignKeyConstraint(["pack_version_id"], ["catalogue_pack_version.pack_version_id"], ondelete="CASCADE"),)

    pack_version_id: Mapped[int] = mapped_column(primary_key=True)
    deck_key: Mapped[str] = mapped_column(primary_key=True)
    title_tl: Mapped[str]
    title_en: Mapped[str]


class DeckItem(CatalogueBase):
    """An item in a word deck, in order."""

    __tablename__ = "catalogue_deck_item_v"
    __table_args__ = (
        ForeignKeyConstraint(["item_id"], ["catalogue_item.item_id"]),
        ForeignKeyConstraint(
            ["pack_version_id", "deck_key"], ["catalogue_deck_v.pack_version_id", "catalogue_deck_v.deck_key"], ondelete="CASCADE"
        ),
    )

    pack_version_id: Mapped[int] = mapped_column(primary_key=True)
    deck_key: Mapped[str] = mapped_column(primary_key=True)
    item_id: Mapped[int] = mapped_column(primary_key=True)
    position: Mapped[int]


class ParadigmCell(CatalogueBase):
    """Paradigm cells defined by the pack, for example present.2sg.inverted, past.pl or plural."""

    __tablename__ = "catalogue_paradigm_cell_v"
    __table_args__ = (ForeignKeyConstraint(["pack_version_id"], ["catalogue_pack_version.pack_version_id"], ondelete="CASCADE"),)

    pack_version_id: Mapped[int] = mapped_column(primary_key=True)
    cell_key: Mapped[str] = mapped_column(primary_key=True)
    upos: Mapped[str]
    form_type: Mapped[str]
    ud_feats: Mapped[str | None]
    label_tl: Mapped[str]
    label_en: Mapped[str]
    position: Mapped[int]


class Form(CatalogueBase):
    """Inflected forms. A cell can have more than one variant (zei, zegde), and a variant can be limited to one variety.
    A form that does not exist is a row with nonexistent = 1."""

    __tablename__ = "catalogue_form_v"
    __table_args__ = (
        ForeignKeyConstraint(["variety_id"], ["catalogue_variety.variety_id"]),
        ForeignKeyConstraint(
            ["pack_version_id", "lexeme_item_id"], ["catalogue_lexeme_v.pack_version_id", "catalogue_lexeme_v.item_id"], ondelete="CASCADE"
        ),
        ForeignKeyConstraint(
            ["pack_version_id", "cell_key"], ["catalogue_paradigm_cell_v.pack_version_id", "catalogue_paradigm_cell_v.cell_key"]
        ),
    )

    pack_version_id: Mapped[int] = mapped_column(primary_key=True)
    lexeme_item_id: Mapped[int] = mapped_column(primary_key=True)
    cell_key: Mapped[str] = mapped_column(primary_key=True)
    variant_no: Mapped[int] = mapped_column(primary_key=True, server_default=text("1"))
    form: Mapped[str | None]
    variety_id: Mapped[int | None]
    nonexistent: Mapped[bool] = mapped_column(Boolean, server_default=text("0"))


class VerbClass(CatalogueBase):
    """A verb class from pack.yaml, such as irregular."""

    __tablename__ = "catalogue_verb_class_v"
    __table_args__ = (ForeignKeyConstraint(["pack_version_id"], ["catalogue_pack_version.pack_version_id"], ondelete="CASCADE"),)

    pack_version_id: Mapped[int] = mapped_column(primary_key=True)
    class_key: Mapped[str] = mapped_column(primary_key=True)
    label_tl: Mapped[str]
    label_en: Mapped[str]


class Verb(CatalogueBase):
    """The verb details of a lexeme: its class, stem and place in the verb charts."""

    __tablename__ = "catalogue_verb_v"
    __table_args__ = (
        ForeignKeyConstraint(
            ["pack_version_id", "lexeme_item_id"], ["catalogue_lexeme_v.pack_version_id", "catalogue_lexeme_v.item_id"], ondelete="CASCADE"
        ),
        ForeignKeyConstraint(
            ["pack_version_id", "class_key"], ["catalogue_verb_class_v.pack_version_id", "catalogue_verb_class_v.class_key"]
        ),
    )

    pack_version_id: Mapped[int] = mapped_column(primary_key=True)
    lexeme_item_id: Mapped[int] = mapped_column(primary_key=True)
    class_key: Mapped[str]
    stem: Mapped[str]
    vowel_pattern: Mapped[str | None]
    separable_particle: Mapped[str | None]
    subject: Mapped[str] = mapped_column(server_default=text("'any'"))
    chart_rank: Mapped[int | None]
    review_status: Mapped[str] = mapped_column(server_default=text("'draft'"))


class VerbAuxiliary(CatalogueBase):
    """Auxiliaries for the perfect: one row per auxiliary, so a verb with hebben and zijn has two."""

    __tablename__ = "catalogue_verb_auxiliary_v"
    __table_args__ = (
        ForeignKeyConstraint(
            ["pack_version_id", "verb_item_id"], ["catalogue_verb_v.pack_version_id", "catalogue_verb_v.lexeme_item_id"], ondelete="CASCADE"
        ),
        ForeignKeyConstraint(
            ["pack_version_id", "auxiliary_item_id"], ["catalogue_lexeme_v.pack_version_id", "catalogue_lexeme_v.item_id"]
        ),
    )

    pack_version_id: Mapped[int] = mapped_column(primary_key=True)
    verb_item_id: Mapped[int] = mapped_column(primary_key=True)
    auxiliary_item_id: Mapped[int] = mapped_column(primary_key=True)
    condition_en: Mapped[str | None]
    example_tl: Mapped[str | None]
    example_en: Mapped[str | None]


class Speaker(CatalogueBase):
    """Pronunciation per variety and speaker."""

    __tablename__ = "catalogue_speaker_v"
    __table_args__ = (
        ForeignKeyConstraint(["pack_version_id"], ["catalogue_pack_version.pack_version_id"], ondelete="CASCADE"),
        ForeignKeyConstraint(["variety_id"], ["catalogue_variety.variety_id"]),
    )

    pack_version_id: Mapped[int] = mapped_column(primary_key=True)
    speaker_key: Mapped[str] = mapped_column(primary_key=True)
    display_name: Mapped[str]
    variety_id: Mapped[int]
    voice_kind: Mapped[str]


class Pronunciation(CatalogueBase):
    """A pronunciation of an item in one variety, as IPA or as a recording by a speaker, or both."""

    __tablename__ = "catalogue_pronunciation_v"
    __table_args__ = (
        ForeignKeyConstraint(["pack_version_id"], ["catalogue_pack_version.pack_version_id"], ondelete="CASCADE"),
        ForeignKeyConstraint(["item_id"], ["catalogue_item.item_id"]),
        ForeignKeyConstraint(["variety_id"], ["catalogue_variety.variety_id"]),
        ForeignKeyConstraint(["audio_sha256"], ["catalogue_media_asset.sha256"]),
        ForeignKeyConstraint(
            ["pack_version_id", "speaker_key"], ["catalogue_speaker_v.pack_version_id", "catalogue_speaker_v.speaker_key"]
        ),
    )

    pack_version_id: Mapped[int] = mapped_column(primary_key=True)
    pronunciation_no: Mapped[int] = mapped_column(primary_key=True)
    item_id: Mapped[int]
    variety_id: Mapped[int]
    speaker_key: Mapped[str | None]
    ipa: Mapped[str | None]
    audio_sha256: Mapped[str | None]


class Chunk(CatalogueBase):
    """Chunks and formulas."""

    __tablename__ = "catalogue_chunk_v"
    __table_args__ = (
        ForeignKeyConstraint(["pack_version_id"], ["catalogue_pack_version.pack_version_id"], ondelete="CASCADE"),
        ForeignKeyConstraint(["item_id"], ["catalogue_item.item_id"]),
    )

    pack_version_id: Mapped[int] = mapped_column(primary_key=True)
    item_id: Mapped[int] = mapped_column(primary_key=True)
    text_tl: Mapped[str]
    gloss_en: Mapped[str]
    literal_en: Mapped[str | None]
    function_en: Mapped[str | None]
    register: Mapped[str] = mapped_column(server_default=text("'neutral'"))
    level: Mapped[str | None]


class ChunkPart(CatalogueBase):
    """One word of a chunk, in order, linked to its lexeme where there is one."""

    __tablename__ = "catalogue_chunk_part_v"
    __table_args__ = (
        ForeignKeyConstraint(
            ["pack_version_id", "chunk_item_id"], ["catalogue_chunk_v.pack_version_id", "catalogue_chunk_v.item_id"], ondelete="CASCADE"
        ),
        ForeignKeyConstraint(["pack_version_id", "lexeme_item_id"], ["catalogue_lexeme_v.pack_version_id", "catalogue_lexeme_v.item_id"]),
    )

    pack_version_id: Mapped[int] = mapped_column(primary_key=True)
    chunk_item_id: Mapped[int] = mapped_column(primary_key=True)
    position: Mapped[int] = mapped_column(primary_key=True)
    surface: Mapped[str]
    lexeme_item_id: Mapped[int | None]


class GrammarPoint(CatalogueBase):
    """Grammar graph, explanations and rules."""

    __tablename__ = "catalogue_grammar_point_v"
    __table_args__ = (
        ForeignKeyConstraint(["pack_version_id"], ["catalogue_pack_version.pack_version_id"], ondelete="CASCADE"),
        ForeignKeyConstraint(["item_id"], ["catalogue_item.item_id"]),
    )

    pack_version_id: Mapped[int] = mapped_column(primary_key=True)
    item_id: Mapped[int] = mapped_column(primary_key=True)
    title_tl: Mapped[str]
    title_en: Mapped[str]
    level: Mapped[str | None]
    review_status: Mapped[str] = mapped_column(server_default=text("'draft'"))


class GrammarPrerequisite(CatalogueBase):
    """A grammar point that has to be learned before another one."""

    __tablename__ = "catalogue_grammar_prerequisite_v"
    __table_args__ = (
        ForeignKeyConstraint(
            ["pack_version_id", "grammar_item_id"],
            ["catalogue_grammar_point_v.pack_version_id", "catalogue_grammar_point_v.item_id"],
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["pack_version_id", "requires_item_id"], ["catalogue_grammar_point_v.pack_version_id", "catalogue_grammar_point_v.item_id"]
        ),
    )

    pack_version_id: Mapped[int] = mapped_column(primary_key=True)
    grammar_item_id: Mapped[int] = mapped_column(primary_key=True)
    requires_item_id: Mapped[int] = mapped_column(primary_key=True)


class Explanation(CatalogueBase):
    """Explanation sections from the template, at three depths. The *_html columns have the sanitised HTML of the
    Markdown beside them, written by the pack builder (decision record 0009)."""

    __tablename__ = "catalogue_explanation_v"
    __table_args__ = (
        ForeignKeyConstraint(
            ["pack_version_id", "grammar_item_id"],
            ["catalogue_grammar_point_v.pack_version_id", "catalogue_grammar_point_v.item_id"],
            ondelete="CASCADE",
        ),
    )

    pack_version_id: Mapped[int] = mapped_column(primary_key=True)
    grammar_item_id: Mapped[int] = mapped_column(primary_key=True)
    depth: Mapped[str] = mapped_column(primary_key=True)
    section: Mapped[str] = mapped_column(primary_key=True)
    body_en_md: Mapped[str]
    body_tl_md: Mapped[str | None]
    body_en_html: Mapped[str]
    body_tl_html: Mapped[str | None]


class Rule(CatalogueBase):
    """Rules with decision or formation steps, for example niet and geen, 't kofschip and the spelling rules. why_en_html
    is the sanitised HTML of why_en_md, written by the pack builder (decision record 0009)."""

    __tablename__ = "catalogue_rule_v"
    __table_args__ = (
        ForeignKeyConstraint(["pack_version_id"], ["catalogue_pack_version.pack_version_id"], ondelete="CASCADE"),
        ForeignKeyConstraint(["item_id"], ["catalogue_item.item_id"]),
        ForeignKeyConstraint(
            ["pack_version_id", "grammar_item_id"], ["catalogue_grammar_point_v.pack_version_id", "catalogue_grammar_point_v.item_id"]
        ),
    )

    pack_version_id: Mapped[int] = mapped_column(primary_key=True)
    item_id: Mapped[int] = mapped_column(primary_key=True)
    grammar_item_id: Mapped[int | None]
    rule_type: Mapped[str]
    title_tl: Mapped[str]
    title_en: Mapped[str]
    why_en_md: Mapped[str | None]
    review_status: Mapped[str] = mapped_column(server_default=text("'draft'"))
    why_en_html: Mapped[str | None]


class RuleStep(CatalogueBase):
    """A step is an item of its own (key such as nl:grammar:niet-geen#ng-2), so a wrong answer can be linked to the step
    where the learner went wrong."""

    __tablename__ = "catalogue_rule_step_v"
    __table_args__ = (
        ForeignKeyConstraint(["item_id"], ["catalogue_item.item_id"]),
        ForeignKeyConstraint(
            ["pack_version_id", "rule_item_id"], ["catalogue_rule_v.pack_version_id", "catalogue_rule_v.item_id"], ondelete="CASCADE"
        ),
    )

    pack_version_id: Mapped[int] = mapped_column(primary_key=True)
    item_id: Mapped[int] = mapped_column(primary_key=True)
    rule_item_id: Mapped[int]
    position: Mapped[int]
    question_en: Mapped[str]
    question_tl: Mapped[str | None]


class RuleStepOutcome(CatalogueBase):
    """One answer to a rule step's question, what the learner does with it, and the step that follows."""

    __tablename__ = "catalogue_rule_step_outcome_v"
    __table_args__ = (
        ForeignKeyConstraint(
            ["pack_version_id", "step_item_id"],
            ["catalogue_rule_step_v.pack_version_id", "catalogue_rule_step_v.item_id"],
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["pack_version_id", "next_step_item_id"], ["catalogue_rule_step_v.pack_version_id", "catalogue_rule_step_v.item_id"]
        ),
    )

    pack_version_id: Mapped[int] = mapped_column(primary_key=True)
    step_item_id: Mapped[int] = mapped_column(primary_key=True)
    outcome_no: Mapped[int] = mapped_column(primary_key=True)
    answer_en: Mapped[str]
    answer_tl: Mapped[str | None]
    action_en: Mapped[str]
    next_step_item_id: Mapped[int | None]


class RuleExample(CatalogueBase):
    """An example of a rule, linked to the step it shows, with the part of text_tl that the rule is about."""

    __tablename__ = "catalogue_rule_example_v"
    __table_args__ = (
        ForeignKeyConstraint(
            ["pack_version_id", "rule_item_id"], ["catalogue_rule_v.pack_version_id", "catalogue_rule_v.item_id"], ondelete="CASCADE"
        ),
        ForeignKeyConstraint(
            ["pack_version_id", "step_item_id"], ["catalogue_rule_step_v.pack_version_id", "catalogue_rule_step_v.item_id"]
        ),
    )

    pack_version_id: Mapped[int] = mapped_column(primary_key=True)
    rule_item_id: Mapped[int] = mapped_column(primary_key=True)
    example_no: Mapped[int] = mapped_column(primary_key=True)
    text_tl: Mapped[str]
    text_en: Mapped[str]
    step_item_id: Mapped[int | None]
    worked: Mapped[bool] = mapped_column(Boolean, server_default=text("0"))
    focus_start: Mapped[int | None]
    focus_end: Mapped[int | None]


class RuleException(CatalogueBase):
    """An exception to a rule, linked to its lexeme where there is one."""

    __tablename__ = "catalogue_rule_exception_v"
    __table_args__ = (
        ForeignKeyConstraint(
            ["pack_version_id", "rule_item_id"], ["catalogue_rule_v.pack_version_id", "catalogue_rule_v.item_id"], ondelete="CASCADE"
        ),
        ForeignKeyConstraint(["pack_version_id", "lexeme_item_id"], ["catalogue_lexeme_v.pack_version_id", "catalogue_lexeme_v.item_id"]),
    )

    pack_version_id: Mapped[int] = mapped_column(primary_key=True)
    rule_item_id: Mapped[int] = mapped_column(primary_key=True)
    exception_no: Mapped[int] = mapped_column(primary_key=True)
    lexeme_item_id: Mapped[int | None]
    note_en: Mapped[str]
    example_tl: Mapped[str | None]


class VerbRule(CatalogueBase):
    """Which rules apply to a verb (shown beside its chart)."""

    __tablename__ = "catalogue_verb_rule_v"
    __table_args__ = (
        ForeignKeyConstraint(
            ["pack_version_id", "verb_item_id"], ["catalogue_verb_v.pack_version_id", "catalogue_verb_v.lexeme_item_id"], ondelete="CASCADE"
        ),
        ForeignKeyConstraint(["pack_version_id", "rule_item_id"], ["catalogue_rule_v.pack_version_id", "catalogue_rule_v.item_id"]),
    )

    pack_version_id: Mapped[int] = mapped_column(primary_key=True)
    verb_item_id: Mapped[int] = mapped_column(primary_key=True)
    rule_item_id: Mapped[int] = mapped_column(primary_key=True)


class ConfusablePair(CatalogueBase):
    """Grammar points that learners often confuse, for interleaved practice in the mixed run."""

    __tablename__ = "catalogue_confusable_pair_v"
    __table_args__ = (
        ForeignKeyConstraint(["pack_version_id"], ["catalogue_pack_version.pack_version_id"], ondelete="CASCADE"),
        ForeignKeyConstraint(["item_a_id"], ["catalogue_item.item_id"]),
        ForeignKeyConstraint(["item_b_id"], ["catalogue_item.item_id"]),
    )

    pack_version_id: Mapped[int] = mapped_column(primary_key=True)
    item_a_id: Mapped[int] = mapped_column(primary_key=True)
    item_b_id: Mapped[int] = mapped_column(primary_key=True)


class Sound(CatalogueBase):
    """Sounds and minimal pairs."""

    __tablename__ = "catalogue_sound_v"
    __table_args__ = (
        ForeignKeyConstraint(["pack_version_id"], ["catalogue_pack_version.pack_version_id"], ondelete="CASCADE"),
        ForeignKeyConstraint(["item_id"], ["catalogue_item.item_id"]),
    )

    pack_version_id: Mapped[int] = mapped_column(primary_key=True)
    item_id: Mapped[int] = mapped_column(primary_key=True)
    ipa: Mapped[str]
    name_en: Mapped[str]
    description_en: Mapped[str | None]


class SoundContrast(CatalogueBase):
    """Two sounds trained as a pair. A contrast is an item of its own."""

    __tablename__ = "catalogue_sound_contrast_v"
    __table_args__ = (
        ForeignKeyConstraint(["item_id"], ["catalogue_item.item_id"]),
        ForeignKeyConstraint(["pack_version_id", "sound_a_item_id"], ["catalogue_sound_v.pack_version_id", "catalogue_sound_v.item_id"]),
        ForeignKeyConstraint(["pack_version_id", "sound_b_item_id"], ["catalogue_sound_v.pack_version_id", "catalogue_sound_v.item_id"]),
    )

    pack_version_id: Mapped[int] = mapped_column(primary_key=True)
    item_id: Mapped[int] = mapped_column(primary_key=True)
    sound_a_item_id: Mapped[int]
    sound_b_item_id: Mapped[int]
    priority: Mapped[int | None]
    note_en: Mapped[str | None]


class MinimalPair(CatalogueBase):
    """A pair of words that differ in the two sounds of a contrast."""

    __tablename__ = "catalogue_minimal_pair_v"
    __table_args__ = (
        ForeignKeyConstraint(
            ["pack_version_id", "contrast_item_id"],
            ["catalogue_sound_contrast_v.pack_version_id", "catalogue_sound_contrast_v.item_id"],
            ondelete="CASCADE",
        ),
    )

    pack_version_id: Mapped[int] = mapped_column(primary_key=True)
    contrast_item_id: Mapped[int] = mapped_column(primary_key=True)
    pair_no: Mapped[int] = mapped_column(primary_key=True)
    word_a: Mapped[str]
    word_b: Mapped[str]


class MinimalPairAudio(CatalogueBase):
    """A recording of one word of a minimal pair by one speaker."""

    __tablename__ = "catalogue_minimal_pair_audio_v"
    __table_args__ = (
        ForeignKeyConstraint(["audio_sha256"], ["catalogue_media_asset.sha256"]),
        ForeignKeyConstraint(
            ["pack_version_id", "contrast_item_id", "pair_no"],
            ["catalogue_minimal_pair_v.pack_version_id", "catalogue_minimal_pair_v.contrast_item_id", "catalogue_minimal_pair_v.pair_no"],
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["pack_version_id", "speaker_key"], ["catalogue_speaker_v.pack_version_id", "catalogue_speaker_v.speaker_key"]
        ),
    )

    pack_version_id: Mapped[int] = mapped_column(primary_key=True)
    contrast_item_id: Mapped[int] = mapped_column(primary_key=True)
    pair_no: Mapped[int] = mapped_column(primary_key=True)
    side: Mapped[str] = mapped_column(primary_key=True)
    speaker_key: Mapped[str] = mapped_column(primary_key=True)
    audio_sha256: Mapped[str]


class CanDo(CatalogueBase):
    """Can-do descriptors, the components that are measured for a descriptor, and the items that count as evidence."""

    __tablename__ = "catalogue_can_do_v"
    __table_args__ = (
        ForeignKeyConstraint(["pack_version_id"], ["catalogue_pack_version.pack_version_id"], ondelete="CASCADE"),
        ForeignKeyConstraint(["item_id"], ["catalogue_item.item_id"]),
    )

    pack_version_id: Mapped[int] = mapped_column(primary_key=True)
    item_id: Mapped[int] = mapped_column(primary_key=True)
    level: Mapped[str]
    activity: Mapped[str]
    descriptor_en: Mapped[str]
    descriptor_tl: Mapped[str | None]


class CanDoComponent(CatalogueBase):
    """A component of a can-do descriptor that is measured, such as vocabulary or grammar."""

    __tablename__ = "catalogue_can_do_component_v"
    __table_args__ = (
        ForeignKeyConstraint(
            ["pack_version_id", "can_do_item_id"], ["catalogue_can_do_v.pack_version_id", "catalogue_can_do_v.item_id"], ondelete="CASCADE"
        ),
    )

    pack_version_id: Mapped[int] = mapped_column(primary_key=True)
    can_do_item_id: Mapped[int] = mapped_column(primary_key=True)
    component: Mapped[str] = mapped_column(primary_key=True)


class CanDoEvidence(CatalogueBase):
    """An item that counts as evidence for a component of a can-do descriptor, with its weight."""

    __tablename__ = "catalogue_can_do_evidence_v"
    __table_args__ = (
        ForeignKeyConstraint(["item_id"], ["catalogue_item.item_id"]),
        ForeignKeyConstraint(
            ["pack_version_id", "can_do_item_id", "component"],
            [
                "catalogue_can_do_component_v.pack_version_id",
                "catalogue_can_do_component_v.can_do_item_id",
                "catalogue_can_do_component_v.component",
            ],
            ondelete="CASCADE",
        ),
    )

    pack_version_id: Mapped[int] = mapped_column(primary_key=True)
    can_do_item_id: Mapped[int] = mapped_column(primary_key=True)
    component: Mapped[str] = mapped_column(primary_key=True)
    item_id: Mapped[int] = mapped_column(primary_key=True)
    weight: Mapped[float] = mapped_column(server_default=text("1.0"))


class NodeCanDo(CatalogueBase):
    """A can-do descriptor that a course node is aimed at."""

    __tablename__ = "catalogue_node_can_do_v"
    __table_args__ = (
        ForeignKeyConstraint(
            ["pack_version_id", "node_item_id"],
            ["catalogue_course_node_v.pack_version_id", "catalogue_course_node_v.item_id"],
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(["pack_version_id", "can_do_item_id"], ["catalogue_can_do_v.pack_version_id", "catalogue_can_do_v.item_id"]),
    )

    pack_version_id: Mapped[int] = mapped_column(primary_key=True)
    node_item_id: Mapped[int] = mapped_column(primary_key=True)
    can_do_item_id: Mapped[int] = mapped_column(primary_key=True)


class Scenario(CatalogueBase):
    """A role-play situation for the AI conversation partner. Scenarios with the same slot (course node and slot number)
    are alternatives for one place in the course, and the learner's goals are used to choose between them."""

    __tablename__ = "catalogue_scenario_v"
    __table_args__ = (
        ForeignKeyConstraint(["pack_version_id"], ["catalogue_pack_version.pack_version_id"], ondelete="CASCADE"),
        ForeignKeyConstraint(["item_id"], ["catalogue_item.item_id"]),
        ForeignKeyConstraint(["variety_id"], ["catalogue_variety.variety_id"]),
        ForeignKeyConstraint(["pack_version_id", "can_do_item_id"], ["catalogue_can_do_v.pack_version_id", "catalogue_can_do_v.item_id"]),
        ForeignKeyConstraint(
            ["pack_version_id", "slot_node_item_id"], ["catalogue_course_node_v.pack_version_id", "catalogue_course_node_v.item_id"]
        ),
    )

    pack_version_id: Mapped[int] = mapped_column(primary_key=True)
    item_id: Mapped[int] = mapped_column(primary_key=True)
    title_tl: Mapped[str]
    title_en: Mapped[str]
    setting_en: Mapped[str]
    goal_en: Mapped[str]
    role_a_en: Mapped[str]
    role_b_en: Mapped[str]
    register: Mapped[str] = mapped_column(server_default=text("'neutral'"))
    level: Mapped[str]
    can_do_item_id: Mapped[int | None]
    variety_id: Mapped[int | None]
    slot_node_item_id: Mapped[int | None]
    slot_no: Mapped[int | None]


class Goal(CatalogueBase):
    """Learner goals as the pack offers them. The goal keys belong to the app (study_goal) and are the same in every
    pack; the pack has the names and says which goals it offers."""

    __tablename__ = "catalogue_goal_v"
    __table_args__ = (
        ForeignKeyConstraint(["pack_version_id"], ["catalogue_pack_version.pack_version_id"], ondelete="CASCADE"),
        # goal_key refers to study_goal, which has no model here
    )

    pack_version_id: Mapped[int] = mapped_column(primary_key=True)
    goal_key: Mapped[str] = mapped_column(primary_key=True)
    name_tl: Mapped[str]
    name_en: Mapped[str]
    position: Mapped[int]
    offered: Mapped[bool] = mapped_column(Boolean, server_default=text("1"))


class GoalLink(CatalogueBase):
    """Goal tags on scenarios, can-dos and course nodes. An item with no tag is general and is offered to every learner."""

    __tablename__ = "catalogue_goal_link_v"
    __table_args__ = (
        ForeignKeyConstraint(["item_id"], ["catalogue_item.item_id"]),
        ForeignKeyConstraint(
            ["pack_version_id", "goal_key"], ["catalogue_goal_v.pack_version_id", "catalogue_goal_v.goal_key"], ondelete="CASCADE"
        ),
    )

    pack_version_id: Mapped[int] = mapped_column(primary_key=True)
    goal_key: Mapped[str] = mapped_column(primary_key=True)
    item_id: Mapped[int] = mapped_column(primary_key=True)
    weight: Mapped[float] = mapped_column(server_default=text("1.0"))


class Exam(CatalogueBase):
    """Exams a learner can name as a target. available = 0: listed as coming after this release."""

    __tablename__ = "catalogue_exam_v"
    __table_args__ = (
        ForeignKeyConstraint(["pack_version_id"], ["catalogue_pack_version.pack_version_id"], ondelete="CASCADE"),
        ForeignKeyConstraint(
            ["pack_version_id", "level_exam_item_id"], ["catalogue_course_node_v.pack_version_id", "catalogue_course_node_v.item_id"]
        ),
    )

    pack_version_id: Mapped[int] = mapped_column(primary_key=True)
    exam_key: Mapped[str] = mapped_column(primary_key=True)
    name_tl: Mapped[str]
    name_en: Mapped[str]
    issuer: Mapped[str]
    level: Mapped[str]
    skills: Mapped[str]
    url: Mapped[str | None]
    checked_on: Mapped[str]
    level_exam_item_id: Mapped[int | None]
    available: Mapped[bool] = mapped_column(Boolean, server_default=text("1"))


class Module(CatalogueBase):
    """Domain module fields (a module is a course node). Terminology is offered from the first level, and genre and task
    work from the second."""

    __tablename__ = "catalogue_module_v"
    __table_args__ = (
        ForeignKeyConstraint(
            ["pack_version_id", "item_id"],
            ["catalogue_course_node_v.pack_version_id", "catalogue_course_node_v.item_id"],
            ondelete="CASCADE",
        ),
    )

    pack_version_id: Mapped[int] = mapped_column(primary_key=True)
    item_id: Mapped[int] = mapped_column(primary_key=True)
    terminology_from: Mapped[str]
    tasks_from: Mapped[str]


class TranscriptLine(CatalogueBase):
    """Transcripts and word timings for pack audio and video."""

    __tablename__ = "catalogue_transcript_line_v"
    __table_args__ = (
        ForeignKeyConstraint(["pack_version_id"], ["catalogue_pack_version.pack_version_id"], ondelete="CASCADE"),
        ForeignKeyConstraint(["media_sha256"], ["catalogue_media_asset.sha256"]),
    )

    pack_version_id: Mapped[int] = mapped_column(primary_key=True)
    media_sha256: Mapped[str] = mapped_column(primary_key=True)
    line_no: Mapped[int] = mapped_column(primary_key=True)
    speaker_label: Mapped[str | None]
    start_ms: Mapped[int]
    end_ms: Mapped[int]
    text_tl: Mapped[str]
    text_en: Mapped[str | None]
    transliteration: Mapped[str | None]


class AlignmentToken(CatalogueBase):
    """One word of a transcript line with its timing, and the item and grammar point it is linked to where there are
    any."""

    __tablename__ = "catalogue_alignment_token_v"
    __table_args__ = (
        ForeignKeyConstraint(["item_id"], ["catalogue_item.item_id"]),
        ForeignKeyConstraint(["grammar_item_id"], ["catalogue_item.item_id"]),
        ForeignKeyConstraint(
            ["pack_version_id", "media_sha256", "line_no"],
            [
                "catalogue_transcript_line_v.pack_version_id",
                "catalogue_transcript_line_v.media_sha256",
                "catalogue_transcript_line_v.line_no",
            ],
            ondelete="CASCADE",
        ),
    )

    pack_version_id: Mapped[int] = mapped_column(primary_key=True)
    media_sha256: Mapped[str] = mapped_column(primary_key=True)
    line_no: Mapped[int] = mapped_column(primary_key=True)
    token_no: Mapped[int] = mapped_column(primary_key=True)
    surface: Mapped[str]
    start_ms: Mapped[int]
    end_ms: Mapped[int]
    item_id: Mapped[int | None]
    grammar_item_id: Mapped[int | None]
