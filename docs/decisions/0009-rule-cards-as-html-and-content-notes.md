---
status: accepted
date: 2026-12-01
decision-makers: lead session
---

# Rule cards as HTML, and content notes on pictures

The lead session accepted this record on 1 December 2026.

## Context and problem statement

The M1 contract was frozen in decision record [0004](0004-m1-contracts.md). Under that record, `getRuleCard` sends the rule explanations as Markdown, and the client renders them to elements so that they work under Trusted Types. The acceptance criteria of story E03-002, the pack builder, say something else. In the backlog, the Markdown of a rule card is rendered to sanitised HTML with markdown-it-py and nh3 when the pack is built, so that the client has no Markdown parser. The pack builder in pull request #78 is written to the backlog.

The pack builder also leaves pictures that show nudity out of a build until story E16-018 is done. It finds them by a field `content_note` in the media record, but the media schema had no such field, so a pack with one failed its schema check.

Which of the two is right for the contract on rule cards, and how is the note on a picture written?

## Decision outcome

The contract is brought in line with the backlog. Record 0004 is being reviewed by the owner and is not changed. Where the two records differ, this record holds.

### Rule cards

- In `getRuleCard`, `Explanation` has the new required fields `bodyEnHtml` and `bodyTlHtml`, and `Rule` has `whyEnHtml`. They have the HTML that the pack builder writes. The client uses these fields.
- The Markdown fields `bodyEnMd`, `bodyTlMd` and `whyEnMd` are kept in the answer as the Markdown source, for compatibility with record 0004. They are marked `deprecated: true` and will be removed when the API next changes version. The client does not use them. The pack file has both forms, so the server can send both once the route is built.
- The pack builder renders the Markdown as CommonMark with markdown-it-py, with raw HTML switched off, and then cleans the HTML with nh3. The elements allowed are `p`, `br`, `em`, `strong`, `code`, `pre`, `blockquote`, `ul`, `ol`, `li`, `a`, `hr` and `h3` to `h6`. The attributes allowed are `href` on `a` and `start` on `ol`. A link keeps its address when it is an `https:` address, and it has `rel="noopener noreferrer"`. Pictures are not allowed, because the media files of a pack are named by their SHA-256 and not by an address. Scripts, styles and comments are removed.
- The descriptions of the three fields in `contracts/openapi.yaml` give these lists. A test in `server/tests/test_rule_card_contract.py` checks that the examples keep to them. Another test there compares them with the lists in `franca.catalogue.rule_cards`. It is skipped until pull request #78 is merged.
- In the pack file, a Markdown field has the HTML beside it, in a field whose name ends in `_html` in place of `_md`. The pack file is described in `contracts/pack/README.md`, in the section "The pack file".
- `RuleCardSection` in `contracts/ui/components.ts` takes `bodyEnHtml` and `bodyTlHtml` in place of `bodyEnMd` and `bodyTlMd`. A test in `client/src/contracts.test.ts` fails if the Markdown fields come back.

The HTML is made on the server when the pack is built, where the sanitiser is tested, and not on the learner's device. The client is smaller without a Markdown parser, and there is one place where the rule-card text is cleaned.

### Trusted Types

Record 0004 sent Markdown so that the client would not insert an HTML string. The Content-Security-Policy in `infra/caddy/Caddyfile` has `require-trusted-types-for 'script'` and `trusted-types 'none'`, so the browser refuses an HTML string in `innerHTML` and in the parsers that take HTML. The rule card of story E15-004 therefore needs a named Trusted Types policy that is used for rule-card HTML from the API and for nothing else. In that story, `trusted-types 'none'` in the Caddyfile is changed to the policy's name. The check of the security headers in `infra/tests/security_headers.py` allows one named policy. Whether the policy cleans the HTML again in the browser is decided in story E15-004.

Update of 2 December 2026, from story E15-004: the policy is named `franca-rule-card`, and it is the one name in `trusted-types` in the Caddyfile. It is also the one name that `infra/tests/security_headers.py` allows (`TRUSTED_TYPES_POLICIES`), apart from `'none'`. The HTML is cleaned again in the browser, with the pack builder's lists of elements and attributes, in `client/src/components/rule-card/rule-html.ts`. The policy passes the string on unchanged to `DOMParser`, whose document has no browsing context, so nothing in it is run or loaded. The allowed elements are then made again in the page's document, with their allowed attributes and their text, and no HTML string reaches an element of the page. Rule-card text is still cleaned on the server when the pack is built. The second cleaning is there in case the pack builder has a fault or a pack file was changed after it was built. No package was added to the client for it. A Semgrep rule (`franca.typescript.html-parser` in `.semgrep/typescript-html.yaml`) fails on an HTML parser or a new Trusted Types policy anywhere else in the code. The headings of a section are moved two levels down, so that they come under the name of the section on the card.

### Content notes on pictures

`contracts/pack/media.schema.json` has an optional field `content_note`, with one allowed value, `nudity`. Pictures with this note are left out of builds until story E16-018 is done. The places that use such a picture are left out with it, and the manifest of the pack file lists the media records that were left out. The design notes for M1 name no other value, and another value would be a change to the contract. The test is `test_a_picture_can_have_a_content_note_from_the_list` in `contracts/pack/tests/test_pack_schemas.py`.

### No new API version

The change is additive. The HTML fields are added to the answer, and no field is taken out or changed in type, so oasdiff reports no breaking change. Under record 0004, a breaking change needs a new API version. This change is not one, so the API stays at `v1` without an exception to that rule.

### Consequences

- The importer (story E03-004) reads the HTML from the pack file. The tables `catalogue_explanation_v` and `catalogue_rule_v` have no columns for the HTML. In that story, columns for the HTML are added with a migration, or the route reads the HTML from the pack file.
  - Update of 1 December 2026: the columns were added in migration 0006. They are `body_en_html` and `body_tl_html` in `catalogue_explanation_v` and `why_en_html` in `catalogue_rule_v`. `body_en_html` is NOT NULL, because the English Markdown of an explanation is required in the pack schema and the pack builder writes its HTML. The other two are NULL when there is no Markdown beside them.
- The deprecated Markdown fields are removed in the next API version.
- Story E15-004 adds the Trusted Types policy and the change to the Content-Security-Policy, with a browser test under the policy.
- Pull request #78 can take out the note in `franca.catalogue.pack_build` that says the media schema has no `content_note` yet.
