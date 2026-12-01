"""The media files that learners may fetch (story E04-004).

A file may be fetched when the active version of a pack uses it: in a content table (view catalogue_version_media) or
in the photos of an activity's payload. The files of retired versions are kept for a rollback, but they are not
served, so a file that is not in the new version of a pack cannot be fetched through an old link. After a rollback the
file is served again. The view catalogue_media_in_use is not used here, because it has the files of retired versions as
well.

Library files (library_item and library_caption_track) are not served yet. The library is a later story, and a file
that a learner added needs a check that the learner may have it.
"""

from sqlalchemy import text
from sqlalchemy.orm import Session

from franca.catalogue.models import MediaAsset

# instr() comes before json_each, so the payloads that do not name the file are passed over without being parsed.
_IN_ACTIVE_VERSION = text(
    """
    SELECT EXISTS (
        SELECT 1 FROM catalogue_version_media vm
        JOIN catalogue_active_version a USING (pack_version_id)
        WHERE vm.sha256 = :sha256
    ) OR EXISTS (
        SELECT 1 FROM catalogue_activity_v act
        JOIN catalogue_active_version a USING (pack_version_id)
        WHERE instr(act.payload, :sha256) > 0
          AND EXISTS (SELECT 1 FROM json_each(act.payload, '$.photos') photo WHERE photo.value = :sha256)
    )
    """
)


def served_media(session: Session, sha256: str) -> MediaAsset | None:
    """The asset row of the file, when the active version of a pack uses it. Otherwise None."""
    if not session.execute(_IN_ACTIVE_VERSION, {"sha256": sha256}).scalar():
        return None
    return session.get(MediaAsset, sha256)
