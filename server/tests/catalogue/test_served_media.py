"""The media files that the media routes may serve (franca.catalogue.served_media, story E04-004): the files that the
active version of a pack uses, so that a file that an update left out cannot be reached any more."""

from sqlalchemy import Engine
from sqlalchemy.orm import Session

from franca.catalogue import served_media
from media_fixture import MediaFile, activate_version, add_pack_version

OLD = MediaFile("9f86d081884c7d659a2feaa0c55ad015a3bf4f1b2b0b822cd15d6c15b0f00a08", "audio/ogg", 4)
NEW = MediaFile("2c26b46b68ffc68ff99b453c1d30413413422d706483bfa0f98a5e886266e7ae", "video/webm", 3, 60000)
PHOTO = MediaFile("fcde2b2edba56bf408601fb721fe9b5c338d10ee429ea04fae5511b68fbf8fb9", "image/webp", 3)


def served(engine: Engine, sha256: str) -> str | None:
    with Session(engine) as session:
        asset = served_media(session, sha256)
        return None if asset is None else asset.mime


def test_a_file_of_the_active_version_is_served(engine: Engine) -> None:
    with engine.begin() as connection:
        add_pack_version(connection, "1.0.0", [NEW])
    assert served(engine, NEW.sha256) == "video/webm"


def test_a_file_that_an_update_left_out_is_not_served(engine: Engine) -> None:
    with engine.begin() as connection:
        first = add_pack_version(connection, "1.0.0", [OLD])
        add_pack_version(connection, "1.1.0", [NEW])
    # The asset row and the retired version are kept, for a rollback, so catalogue_media_in_use still lists the file.
    assert served(engine, OLD.sha256) is None
    assert served(engine, NEW.sha256) == "video/webm"
    with engine.begin() as connection:
        activate_version(connection, first)
    assert served(engine, OLD.sha256) == "audio/ogg"
    assert served(engine, NEW.sha256) is None


def test_a_version_that_is_importing_is_not_served(engine: Engine) -> None:
    with engine.begin() as connection:
        add_pack_version(connection, "1.0.0", [NEW], activate=False)
    assert served(engine, NEW.sha256) is None


def test_a_photo_in_an_activity_is_served(engine: Engine) -> None:
    # Photos are named in the activity's payload, which catalogue_version_media does not read.
    with engine.begin() as connection:
        add_pack_version(connection, "1.0.0", photos=[PHOTO])
    assert served(engine, PHOTO.sha256) == "image/webp"


def test_an_unknown_file_is_not_served(engine: Engine) -> None:
    with engine.begin() as connection:
        add_pack_version(connection, "1.0.0", [NEW])
    assert served(engine, OLD.sha256) is None
