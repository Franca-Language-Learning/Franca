"""The focus of a rule example, and the photos of activities in catalogue_media_in_use (decision record 0011).

Revision ID: 0007
Revises: 0006
Created: 2026-12-01

Story E03-008: catalogue_rule_example_v has the columns focus_start and focus_end, for the part of the example that the
rule is about. getRuleCard sends them as the example's focus. The columns may be NULL, so they are added with ALTER
TABLE, and the rule examples of a pack imported before the upgrade keep their rows with no focus.

Story E04-007: the view catalogue_version_photo has the photos that activities name in their payload, and
catalogue_media_in_use lists them, so that a purge job that reads it does not delete a photo of a pack version. The
triggers catalogue_media_asset_rights_frozen and catalogue_pack_version_shareable_media read the view as well, so the
rights of a photo cannot be changed after import, and a shareable pack version cannot be activated with a private
photo. The SQL is copied from contracts/db/tables.sql.
"""

from alembic import op

revision = "0007"
down_revision = "0006"
branch_labels = None
depends_on = None

FOCUS_COLUMNS = (
    "ALTER TABLE catalogue_rule_example_v ADD COLUMN focus_start INTEGER CHECK (focus_start >= 0)",
    """ALTER TABLE catalogue_rule_example_v ADD COLUMN focus_end INTEGER CHECK ((focus_end IS NULL) = (focus_start IS NULL)
                                     AND (focus_end IS NULL OR (focus_end > focus_start AND focus_end <= length(text_tl))))""",
)
VERSION_PHOTO = """CREATE VIEW catalogue_version_photo AS
SELECT act.pack_version_id, act.item_id, photo.value AS sha256
FROM catalogue_activity_v act, json_each(act.payload, '$.photos') photo
WHERE json_type(act.payload, '$.photos') = 'array' AND photo.type = 'text'
  AND length(photo.value) = 64 AND photo.value NOT GLOB '*[^0-9a-f]*'"""
MEDIA_IN_USE_WITH_PHOTOS = """CREATE VIEW catalogue_media_in_use AS
SELECT DISTINCT sha256 FROM catalogue_version_media
UNION SELECT sha256 FROM catalogue_version_photo
UNION SELECT media_sha256 FROM library_item WHERE media_sha256 IS NOT NULL
UNION SELECT vtt_sha256 FROM library_caption_track"""
MEDIA_IN_USE_WITHOUT_PHOTOS = """CREATE VIEW catalogue_media_in_use AS
SELECT DISTINCT sha256 FROM catalogue_version_media
UNION SELECT media_sha256 FROM library_item WHERE media_sha256 IS NOT NULL
UNION SELECT vtt_sha256 FROM library_caption_track"""

RIGHTS_FROZEN_WITH_PHOTOS = """CREATE TRIGGER catalogue_media_asset_rights_frozen BEFORE UPDATE OF rights_scope, licence_code ON catalogue_media_asset
WHEN EXISTS (SELECT 1 FROM catalogue_version_media vm JOIN catalogue_pack_version v USING (pack_version_id)
             WHERE vm.sha256 = OLD.sha256 AND v.status <> 'importing')
  OR EXISTS (SELECT 1 FROM catalogue_version_photo vp JOIN catalogue_pack_version v USING (pack_version_id)
             WHERE vp.sha256 = OLD.sha256 AND v.status <> 'importing')
  OR (NEW.rights_scope = 'shareable' AND (SELECT shareable FROM catalogue_licence WHERE licence_code = NEW.licence_code) = 0)
BEGIN
    SELECT RAISE(ABORT, 'the rights of this file cannot be changed');
END"""
RIGHTS_FROZEN_WITHOUT_PHOTOS = """CREATE TRIGGER catalogue_media_asset_rights_frozen BEFORE UPDATE OF rights_scope, licence_code ON catalogue_media_asset
WHEN EXISTS (SELECT 1 FROM catalogue_version_media vm JOIN catalogue_pack_version v USING (pack_version_id)
             WHERE vm.sha256 = OLD.sha256 AND v.status <> 'importing')
  OR (NEW.rights_scope = 'shareable' AND (SELECT shareable FROM catalogue_licence WHERE licence_code = NEW.licence_code) = 0)
BEGIN
    SELECT RAISE(ABORT, 'the rights of this file cannot be changed');
END"""
SHAREABLE_MEDIA_WITH_PHOTOS = """CREATE TRIGGER catalogue_pack_version_shareable_media BEFORE UPDATE OF status ON catalogue_pack_version
WHEN NEW.status = 'active' AND NEW.distribution = 'shareable'
 AND (EXISTS (SELECT 1 FROM catalogue_version_media vm
              JOIN catalogue_media_asset m ON m.sha256 = vm.sha256
              WHERE vm.pack_version_id = NEW.pack_version_id AND m.rights_scope = 'private')
      OR EXISTS (SELECT 1 FROM catalogue_version_photo vp
                 JOIN catalogue_media_asset m ON m.sha256 = vp.sha256
                 WHERE vp.pack_version_id = NEW.pack_version_id AND m.rights_scope = 'private'))
BEGIN
    SELECT RAISE(ABORT, 'a shareable pack version uses private media');
END"""
SHAREABLE_MEDIA_WITHOUT_PHOTOS = """CREATE TRIGGER catalogue_pack_version_shareable_media BEFORE UPDATE OF status ON catalogue_pack_version
WHEN NEW.status = 'active' AND NEW.distribution = 'shareable'
 AND EXISTS (SELECT 1 FROM catalogue_version_media vm
             JOIN catalogue_media_asset m ON m.sha256 = vm.sha256
             WHERE vm.pack_version_id = NEW.pack_version_id AND m.rights_scope = 'private')
BEGIN
    SELECT RAISE(ABORT, 'a shareable pack version uses private media');
END"""
DROP_MEDIA_TRIGGERS = (
    "DROP TRIGGER catalogue_media_asset_rights_frozen",
    "DROP TRIGGER catalogue_pack_version_shareable_media",
)


def upgrade() -> None:
    connection = op.get_bind()
    for column in FOCUS_COLUMNS:
        connection.exec_driver_sql(column)
    connection.exec_driver_sql("DROP VIEW catalogue_media_in_use")
    connection.exec_driver_sql(VERSION_PHOTO)
    connection.exec_driver_sql(MEDIA_IN_USE_WITH_PHOTOS)
    for statement in DROP_MEDIA_TRIGGERS:
        connection.exec_driver_sql(statement)
    connection.exec_driver_sql(RIGHTS_FROZEN_WITH_PHOTOS)
    connection.exec_driver_sql(SHAREABLE_MEDIA_WITH_PHOTOS)


def downgrade() -> None:
    # The check of focus_end names focus_start, so focus_end is dropped first. The focus of each example is lost.
    connection = op.get_bind()
    for statement in DROP_MEDIA_TRIGGERS:
        connection.exec_driver_sql(statement)
    connection.exec_driver_sql(RIGHTS_FROZEN_WITHOUT_PHOTOS)
    connection.exec_driver_sql(SHAREABLE_MEDIA_WITHOUT_PHOTOS)
    connection.exec_driver_sql("DROP VIEW catalogue_media_in_use")
    connection.exec_driver_sql("DROP VIEW catalogue_version_photo")
    connection.exec_driver_sql(MEDIA_IN_USE_WITHOUT_PHOTOS)
    connection.exec_driver_sql("ALTER TABLE catalogue_rule_example_v DROP COLUMN focus_end")
    connection.exec_driver_sql("ALTER TABLE catalogue_rule_example_v DROP COLUMN focus_start")
