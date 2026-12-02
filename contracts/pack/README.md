# Language pack schemas

A language pack is a folder of YAML files. There is a JSON Schema (draft 2020-12) for each type of file, and the files are checked against their schemas by `tools/validate_pack.py`, and by the pack builder (story E03-002) before anything is imported. The fixture pack in `packs/fixture/` has an example of each type of file. The fixture pack is checked by the tests in `tests/`, and by `tools/validate_pack.py` in `scripts/check`.

| File in the pack | Schema | What the file has |
|---|---|---|
| `pack.yaml` | `pack.schema.json` | The language, its varieties and speakers, paradigm cells, verb classes, word decks, learner goals, exams and definite articles |
| `course-config.yaml` | `course-config.schema.json` | The settings for the lesson planner |
| `lexicon/<name>.yaml` | `lexeme.schema.json` | A word: its senses, forms, verb details and pronunciation |
| `chunks/<name>.yaml` | `chunk.schema.json` | A fixed phrase or pattern |
| `grammar/<name>.yaml` | `grammar-point.schema.json` | A grammar point: explanations, decision rules, examples, exceptions and checker rules |
| `sounds/<name>.yaml` | `sound.schema.json` | A sound, or a contrast between two sounds with minimal pairs |
| `scenarios/<name>.yaml` | `scenario.schema.json` | A scenario for the AI conversation partner |
| `course/<name>.node.yaml` | `course-node.schema.json` | A level, stage, unit or domain module in the course tree |
| `course/<name>.lesson.yaml` | `lesson.schema.json` | A lesson: its place in the unit, what it teaches and builds on, and its activities with their content, accepted answers, help ladder rungs and answer tests |
| `course/<name>.can-do.yaml` | `can-do.schema.json` | A can-do descriptor and the items that count as evidence for it |
| `media/<name>.yaml` | `media.schema.json` | The record of a media file, with its licence and rights details and, for audio and video, a transcript. The file itself is kept in the media store, not in the pack folder |
| `strings/<name>.yaml` | `strings.schema.json` | Interface text, element names and the glossary in the pack's language |

`common.schema.json` has the definitions the other schemas share, such as item keys, levels and bilingual text. Some lists of allowed values (levels, registers, review states, parts of speech, media types and rights) are the same as the CHECK lists in `../db/schema.sql`. Others (licences, learner goals, interface elements and error types) are the same as the reference data in `../db/seed.sql`. There is a test that fails if a list differs from the database. The lengths and ranges that the schemas copy from the database, such as the weight of a goal or the length of an element name, are not compared by a test.

## Checking a pack folder

The YAML files in a pack folder are checked against the schemas by `tools/validate_pack.py`, with the format checker, so that a date such as 2026-13-45 is a problem. A pack folder with no `pack.yaml` at its top is reported as `pack.yaml: missing-pack-file`, because a pack without it is not complete. A `pack.yaml` in a subfolder does not count, and neither does a folder named `pack.yaml`. No other file is required: `course-config.yaml` and the other files in the table above are checked when they are there, and a pack without them has no problem for that. A mapping with a duplicate key is a problem, and so is a file whose path matches no file type. The checks across files in the next section are not made.

The log of a workflow in Franca-Content can be read by people with access to that repository, who can read the pack as well. Apart from the file paths, there is no text from the pack in the output, so a log can be shared, for example in an issue, without sharing course text. A problem is printed as one line in the form `<path>: <rule> at <place>`, where the path is relative to the pack folder. Rule names are the JSON Schema keywords, such as `required` or `enum`, and these names for problems found outside the schemas: `missing-pack-file`, `duplicate-key`, `non-string-key`, `yaml-syntax`, `yaml-value`, `too-deep`, `too-large`, `encoding`, `unreadable`, `symlink`, `not-a-file`, `unknown-file-type`, `unresolvable-ref` and `internal-error-<type>`. The place is a JSON pointer, with `*` for a key that the schemas do not name, or a line and column for a YAML error. The last line has the number of files checked and the number of problems. A missing file is counted as a problem, not as a file checked. The exit code is 0 for no problems, 1 for problems and 2 for a usage error.

The file paths are printed because a problem is no use without them. In Franca-Content they are file names such as `lexicon/<word>.yaml`, so a word can be seen in the log. That is accepted, because a file name is a key, not course text such as an example sentence or a translation. A character in a path that cannot be printed is written as an escape such as `\x0a`, and a path that starts with `::` has `./` in front, so that a file name cannot add a line or a workflow command to the log.

A symlink is reported and not followed, because it can point outside the pack. A YAML-named entry that is not a regular file, such as a named pipe, is reported as `not-a-file` and not opened. A file over 5 MB is reported as `too-large` and not read, and so is a file with more than a million values when each alias (`*name`) is counted in full.

The command is run with the locked packages of the server (`uv.lock` at the root of the repository), and there is no network access once they are installed. From the root of a checkout:

```
uv run --project server --frozen --no-dev python -I tools/validate_pack.py packs/fixture
```

uv installs the runtime packages of the server, not only the three that the command uses, so the first run can take a minute or so.

To run it in a workflow in another repository, such as Franca-Content:

1. Check out this repository at a pinned commit into a folder, for example `franca`, with `actions/checkout` (`repository: Franca-Language-Learning/Franca`, `ref: <commit>`, `path: franca`, `persist-credentials: false`).
2. Install uv with `astral-sh/setup-uv`, with `working-directory: franca`, so that the uv version pinned in `franca/pyproject.toml` is installed.
3. Run `uv run --project franca/server --frozen --no-dev python -I franca/tools/validate_pack.py <pack folder>`. The pack folder is the folder with `pack.yaml`, not the root of the content repository. If it is run on the root, the workflow files in `.github/` are reported as `unknown-file-type`.

With Harden-Runner in block mode, these hosts are needed: `github.com` and `api.github.com` for the checkout, `releases.astral.sh` and `release-assets.githubusercontent.com` for uv and Python 3.14, and `files.pythonhosted.org` for the packages.

## Checks made by the pack builder

Each file is checked against its schema on its own, with the format checker, and a file with a duplicate key in a mapping is refused when it is loaded. The checks in this list cannot be written in JSON Schema, so they are made by the pack builder (story E03-002):

- A key that one file refers to is defined in the pack, and the type of file it is defined in fits the place where it is used.
- Keys that have to be unique within a list are unique: varieties, speakers, paradigm cells, verb classes, decks, goals and exams in `pack.yaml`, explanation sections, step ids and checker rule ids in a grammar file, glossary keys, the evidence items of a can-do component, and the pictures of a sense.
- A form that does not exist is the only variant in its cell.
- A grammar point does not require itself.
- In a domain module, `terminology_from` is not later than `tasks_from`.
- In a transcript, a line or a word ends after it starts.
- The size and hash of each media file match the media store.
- A lesson included in a build has a unit, a position, a role and a title in both languages, and each of its activities has a type. The schema allows a lesson without them, and a title as a string, so that lesson files written before M1 still pass.
- A gap in a typed activity has one preferred answer, each gap in the segments has an entry in answers, and a variety named in an accepted answer is one that `pack.yaml` lists.
- The steps on the help path of a gap are steps of the activity's rule, in an order that the rule allows, and each outcome number is one that the step has.
- Each answer test gives the verdict it expects (story E03-002).
- The id and the course-language prompt (`prompt.tl`) of a recall card (a `retrieval_card` with `direction: recall`) do not have its answer in them as whole words. The English prompt (`prompt.en`) is not looked at, because the learner reads it as English, so "in" in "Fill in the gap" is not the Dutch word *in*. The answer is an accepted answer, or the last part of a production target's key, its lemma or text, or one of its forms. An apostrophe inside a word is part of the word, so `'t` is not found in `don't`. The id is seen by the learner before the answer (decision record 0010).
- The id and the course-language prompt of an activity with gaps, such as a cloze, do not have the answer of a gap in them, found in the same way. The answer is an accepted answer of a gap, or a production target that is a word or a chunk, because such a target is typed in a gap (story E04-008).
- The id and the course-language prompt of an activity do not name a word hidden on another card of the same lesson: the answer of a recall card, or a word or chunk that is typed in a gap. The accepted answers of a gap are not looked for in other activities, because the answer of a grammar gap, such as an article, is a word that ordinary prompts have in them. A word with a closed part of speech (ADP, AUX, CCONJ, DET, NUM, PART, PRON or SCONJ) is not looked for in other activities either, for the same reason. A recognition card may name the word that it shows. An activity with a recording is given to the learner as media and not as gaps, so it hides no word.
- A speaker named by an activity is one that `pack.yaml` lists, and a photo is a picture with a media record.
- When `pack.yaml` has `definite_articles`, each gender of a noun (a `Gender` value in a lexicon file with `upos: NOUN`) has an article under `by_gender`. A pack without `definite_articles` is not checked, because a language can have gender and no articles (story E03-009).
- The focus of a rule example starts before it ends, and does not end past the end of the example's `tl`. The start and the end are counted in Unicode code points, from 0, and the end is the character after the focus. Neither is just before a combining mark, so a letter is not split from its accent (story E03-008).
- The hint and the steps of a gap do not have an answer of the activity in them in the course language (story E03-010). See the next section.
- The key of a word (a lexicon file) is the one that the key rule in `server/src/franca/catalogue/item_keys.py` gives it. A word in an earlier version keeps its key, and a key that an earlier version used is not given to a new word. The earlier versions are known from their pack files, which are named on the builder's command line. A lemma with no automatic key stops the build and is named, and there are not two lexicon files with the same lemma and part of speech (story E03-007).

## The answer in hints and steps

The first two rungs of the help ladder are read before the learner answers, so the pack builder refuses a gap whose help in the course language has an answer of its activity in it. The problem is named `answer-in-help`. These texts are looked at:

- the hint of the gap (`hint.tl` under `answers`);
- the question (`question.tl` in the grammar file) and the outcome answers (`answer.tl` under `outcomes`) of each step on the gap's path through the activity's `rule`, which are on the steps rung;
- the question of each step that a checker rule of the activity's grammar points names (`step` under `checker_rules`), when a gap of the activity has a hint. After a wrong answer, the hint is the question of the step that the feedback names. A gap with no hint has no hint rung.

The answers and the word rules are the same as for the id and the prompt of a recall card or an activity with gaps. An answer is an accepted answer of any gap of the activity, because the help of one gap can be opened before the other gaps are answered, or a production target that is a word or a chunk. The answer has to be there as whole words, in upper or lower case, and an apostrophe inside a word is part of the word. A step is often on the path of many gaps, also in the lessons of other grammar points, and it is checked against the gaps that reach it.

An activity with a recording is not looked at, because the learner is given it as media, with no help ladder. The English of a hint or a step (`en`) is not looked at, because the learner reads it as English. The note is shown on the answer rung with the answer, so it is not looked at either. The help of a choice is not checked yet. The problem line has the place of the hint or the step on the gap's path, or the activity for a checker rule's step that is on no path. It says where the answer comes from and in which step's question or outcome it is. It has no text from the pack.

## Definite articles and the other article

When the definite articles of a language differ by gender, they are in `pack.yaml` under `definite_articles` (story E03-009). The field is optional, and a pack without it has no article forms. `by_gender` has the article of a singular noun of each gender, keyed by the `Gender` values of the lexicon files, and `plural` has the article of a plural noun. For Dutch the mapping is:

```yaml
definite_articles:
  by_gender: {Com: de, Neut: het}
  plural: de
```

The mapping is imported into `catalogue_definite_article_v`, with a row for the feature `Gender` for each gender and a row for `Number=Plur` for the plural. The fixture pack has a made-up mapping: `fa` for common gender and the plural, and `fo` for neuter.

The answer checker is given the other forms of the words and chunks of an activity, both in a lesson run (`Course.other_forms`) and in the pack builder's answer tests. For a noun these include the other article, so that an answer with the article of another gender is wrong rather than almost. The other article is worked out from the noun's `Gender` values:

- The noun's own articles are the articles of its genders. The other articles in the singular are the articles of a gender that are not its own. A noun of both genders, which has two `Gender` values, has none. A noun whose meaning changes with the article has the other article of its gender when each meaning has its own lexicon file, and none when both genders are in one file. A noun with no `Gender` has no article forms.
- The other articles in the plural are the articles of a gender other than the plural article.
- The other articles are forms on their own, for a gap with the article alone (*het* where *de* is right). An article of the noun's own genders is not a form on its own, because it is right in the singular, so a noun of both genders has neither article as a form on its own.
- The other articles in the singular are also forms with the lemma, for a gap with the article and the noun (*het tafel* where *de tafel* is right). The other articles in the plural are forms with the plural forms (*het tafels*), also for a noun of both genders. The article and the noun are joined by one space.
- The plural forms are the forms in a paradigm cell whose `ud_feats` have `Number=Plur`. Forms in other cells, such as a diminutive, are left out, because their article need not be the article of the lemma's gender: a Dutch diminutive takes *het*.

The articles of a gender are also given to the error classes. An article typed in place of another article of a gender is named `gender`, unless the parser gave one of the two words another part of speech than `DET`, as for *het* used as a pronoun. Without the mapping, *de* typed for *het* cannot be told apart from another determiner with the Dutch parser, because the parser gives determiners no `Gender`.

Case is not modelled, so in a language whose articles change with case, such as German, the mapping has the articles of the nominative. An article that is joined to the noun, such as French *l'*, is not handled.

## The pack file

The pack builder (story E03-002) writes a pack that passes its checks as one zip file, `<language>-<version>.franca-pack.zip`. The importer (story E03-004) reads this file, not the pack folder. The zip file has `manifest.json` and, under `content/`, the YAML files of the pack as JSON, at the same path with `.json` in place of `.yaml`. These changes are made to the files:

- A Markdown field, whose name ends in `_md`, has a field beside it whose name ends in `_html`, with the Markdown rendered to sanitised HTML. In a grammar file these are `body_en_html` and `body_tl_html` in an explanation and `why_en_html` in a rule. The Markdown is rendered as CommonMark by markdown-it-py with raw HTML switched off, and the HTML is then cleaned by nh3. The elements allowed are `p`, `br`, `em`, `strong`, `code`, `pre`, `blockquote`, `ul`, `ol`, `li`, `a`, `hr` and `h3` to `h6`. The attributes allowed are `href` on `a` and `start` on `ol`. A link keeps its address when it is an `https:` address, and it has `rel="noopener noreferrer"`. Pictures, scripts, styles and comments are removed. The API sends this HTML in `getRuleCard` (decision record 0009), so the client has no Markdown parser.
- The answer tests are left out of the lessons, because they are not imported.
- A picture whose media record has `content_note: nudity` is left out, and so are the places that use it: an entry in the pictures of a sense, an entry in the photos of an activity and the media of an activity. This holds until story E16-018 is done. The media records left out are listed in the manifest.

`manifest.json` has the format of the pack file, the language and version of the pack, the schema version, the build time in UTC, the distribution, the files with their SHA-256 and size, the SHA-256 of the contents, and the media records that were left out. The schema version is a SHA-256 of the schema files in this folder, so a change to a schema gives packs built after it another schema version. A pack built twice with the same build time has the same bytes.

## Data that is not imported into the database

`typology`, `fonts` and `reading_aids` in `pack.yaml`, and the checker rules in grammar files, have no tables. They are kept in the pack file, and where the app reads them from is worked out in story E03-002.

In a lesson file, these fields are kept in `catalogue_activity_v.payload`: the hint, the help path and the note of each gap or choice, the segments and the English of a typed sentence, the options, the direction of a retrieval card, and the variant, photos and speakers of a recording. The answer tests are run by the pack builder and are not imported.

The distribution of a pack version (private or shareable) is not written in `pack.yaml`. It is worked out by the pack builder from the rights of the media files in the pack.

The lesson in `packs/fixture/course/` is the planner's test lesson, and it refers to keys outside the fixture pack. The other keys that the fixture files refer to are defined in the fixture. The pack builder's tests leave the lesson out of the checks across files.
