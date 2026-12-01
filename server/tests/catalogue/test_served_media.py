"""The media files that the media routes may serve (franca.catalogue.served_media, story E04-004): the files that the
active version of a pack uses, so that a file that an update left out cannot be reached any more."""

import json

from sqlalchemy import Engine, text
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


# --- agreement with catalogue_media_in_use

ALL_FILES = (OLD, NEW, PHOTO)


def in_use(engine: Engine) -> set[str]:
    with engine.connect() as connection:
        return set(connection.execute(text("SELECT sha256 FROM catalogue_media_in_use")).scalars())


def served_files(engine: Engine) -> set[str]:
    return {file.sha256 for file in ALL_FILES if served(engine, file.sha256) is not None}


def test_the_files_served_are_the_files_that_the_active_version_has_in_use(engine: Engine) -> None:
    # catalogue_media_in_use is for a purge job that deletes the files no version uses (story E04-007). A file that
    # served_media serves must be in it, photos as well, or the purge job would delete a file that learners fetch.
    with engine.begin() as connection:
        add_pack_version(connection, "1.0.0", [OLD], photos=[PHOTO])
    assert served_files(engine) == in_use(engine) == {OLD.sha256, PHOTO.sha256}
    with engine.begin() as connection:
        add_pack_version(connection, "1.1.0", [NEW])
    # The retired version is kept for a rollback, so its files stay in use, but they are not served.
    assert served_files(engine) == {NEW.sha256}
    assert in_use(engine) == {OLD.sha256, NEW.sha256, PHOTO.sha256}


def test_a_file_named_elsewhere_in_a_payload_is_neither_served_nor_in_use(engine: Engine) -> None:
    with engine.begin() as connection:
        version = add_pack_version(connection, "1.0.0", [NEW], activate=False)
        connection.execute(
            text(
                "INSERT INTO catalogue_media_asset (sha256, mime, byte_size, licence_code, rights_scope, added_at) "
                "VALUES (:sha256, 'image/webp', 3, 'franca-original', 'private', '2026-12-01T09:00:00.000Z')"
            ),
            {"sha256": PHOTO.sha256},
        )
        connection.execute(
            text("INSERT INTO catalogue_item (pack_id, item_key, kind) SELECT pack_id, 'fx:lesson:note#a', 'activity' FROM catalogue_pack")
        )
        connection.execute(
            text(
                "INSERT INTO catalogue_activity_v (pack_version_id, item_id, position, activity_type, purpose, payload) "
                "SELECT :version, item_id, 0, 'scene_video', 'practice', :payload FROM catalogue_item WHERE item_key = 'fx:lesson:note#a'"
            ),
            {"version": version, "payload": json.dumps({"note": PHOTO.sha256, "variant": {"photos": PHOTO.sha256}})},
        )
        activate_version(connection, version)
    assert served(engine, PHOTO.sha256) is None
    assert PHOTO.sha256 not in in_use(engine)
