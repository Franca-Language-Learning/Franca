---
status: accepted
date: 2026-12-01
decision-makers: lead session
---

# The media route as built, photos in use, and the focus of a rule example

This record is for stories E04-007 and E03-008. The lead session accepted it on 1 December 2026. The stories change the M1 contracts of decision record [0004](0004-m1-contracts.md) after the media store (pull request #86) and the rule card route (pull request #87) were built.

## Context and problem statement

These parts of the contracts did not match what was built:

1. In `contracts/openapi.yaml`, `getMediaFile` was described with the media type `application/octet-stream` and "a long cache time". The route sends the media type of the file's asset row, with `Cache-Control: private, max-age=<n>`, where `n` is the number of seconds until the signed link expires.
2. The view `catalogue_media_in_use` is for a purge job, which is planned and not built. A file that is not in the view can be deleted. The view was made from `catalogue_version_media`, which reads the media columns of the content tables. The photos of an audio-with-photos activity are named in the activity's payload and in no column, so they were not in the view. `franca.catalogue.served_media` serves them, so the purge job would have deleted photos that the active version of a pack uses.
3. In `getRuleCard`, `RuleExample.focus` was null, because the pack schema and `catalogue_rule_example_v` had no field for the focus.

## Decision outcome

### getMediaFile

The answers 200 and 206 list the media types that an asset row can have, which are the values of the CHECK constraint on `catalogue_media_asset.mime`. A test in `server/tests/test_m1_contract.py` compares the two lists. The headers `ETag` and `Cache-Control` are described in the answers, and in the 200 answer of `headMediaFile`.

`application/octet-stream` is still listed, although the route does not send it. oasdiff reports a media type taken out of an answer as a breaking change (`response-media-type-removed`), and record 0004 says that a breaking change needs a new API version. The descriptions of the two answers say that the type is listed for compatibility and is not sent. It will be taken out in the next API version. The 416 answer has the header `Content-Range` with the size of the file, as the route sends it.

### Photos in catalogue_media_in_use

There is a new view, `catalogue_version_photo`, with a row for each photo that an activity names under `photos` in its payload. A row has the pack version, the activity's item and the SHA-256. A value is listed when it is text in a `photos` array and has the form of a SHA-256, so the view has no NULL. A NULL in `catalogue_media_in_use` would make a purge query with `NOT IN` find no files at all. `catalogue_media_in_use` is made from `catalogue_version_media`, `catalogue_version_photo` and the two library tables. `catalogue_version_photo` is made from the payload. Under the data model, the fields in the payload are not used in SQL conditions. An exception is made here, because the photos are in no column, and `served_media` read the payload in the same way before this change.

`served_media` reads the same view for photos, so the files that are served and the files that are in use are found by the same SQL. The SHA-256 is looked for in the payload text with `instr()` first, as before, and the view is read for the activities that are found. The tests in `server/tests/catalogue/test_served_media.py` compare the files that are served with the files in `catalogue_media_in_use`. While one version is active, the two are the same. After an update, the files of the retired version stay in use and are not served.

### The focus of a rule example

- In `contracts/pack/grammar-point.schema.json`, a rule example has an optional `focus` with `start` and `end`. They are counted from 0 in Unicode code points of the example's `tl`, and `end` is the code point after the focus. This is how record 0004 counts a range in a text.
- The pack builder checks that `start` is before `end` and that `end` is not past the end of `tl`, with the rule `focus-outside-example` (`franca.catalogue.pack_build`). A schema cannot compare two values.
- The same rule refuses a focus that starts or ends just before a combining mark (Unicode category M). Code points are counted, so in a text in decomposed form a focus could split a letter from its accent. Other grapheme clusters, such as emoji joined with U+200D, are not checked, because that needs a library for grapheme segmentation.
- `catalogue_rule_example_v` has the columns `focus_start` and `focus_end`. Both are NULL, or neither. There is a CHECK constraint with the pack builder's rules on `start` and `end`. It uses `length()`, which counts code points in SQLite. The rule on combining marks is checked by the pack builder alone.
- `getRuleCard` sends them as `focus`, `[start, end]`, and null when the example has no focus. The description of the field says how the two numbers are counted.
- The fixture example of `fx:grammar:niet-geen` has a focus on `geen`, which is `[21, 25]`. The loader in `server/tests/catalogue/catalogue_fixture_pack.py` reads and writes it, so the round-trip test covers it.

### The migration

Migration 0007 adds the two columns with `ALTER TABLE`, so the rule examples of a pack imported before the upgrade keep their rows, with no focus. It makes `catalogue_version_photo`, and makes `catalogue_media_in_use` and the two triggers on media rights again. The downgrade drops the focus and puts the earlier view and triggers back.

### The contract change

oasdiff reports 0 errors and 0 warnings. The changes are the media types and headers that are added to `getMediaFile` and `headMediaFile`, and the descriptions. The API stays at `v1`.

### Consequences

- The importer (story E03-004) writes `focus.start` and `focus.end` into `focus_start` and `focus_end`.
- The client converts the focus to UTF-16 units where it underlines the text, as record 0004 says.
- The purge job reads `catalogue_media_in_use` and does not need to read payloads itself.
- The triggers `catalogue_media_asset_rights_frozen` and `catalogue_pack_version_shareable_media` read `catalogue_version_photo` as well as `catalogue_version_media`. The rights of a file that is used as a photo cannot be changed once a version that uses it is installed, and a shareable pack version with a private photo cannot be activated.
