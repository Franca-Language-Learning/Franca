---
status: proposed
date: 2026-12-01
decision-makers: lead session
---

# Recall cards without the answer in the lesson

This record is for story E04-006. The lead session has not accepted it yet.

## Context and problem statement

A recall card gives the learner a cue in English and asks for the word in the course language. In the review of pull request #82, it was found that the answer of `getLesson` has the word in it before the learner answers:

- The card's `itemKey`, such as `fx:lexeme:zakje`, ends in the word.
- The lesson's `teaches` list has the word as its label, with the key.
- The `items` and `productionTargets` lists of the card, and of other activities that practise the word, have the key.
- The card's picture has a description in the course language, which can name the word.
- The card's `audio` is the recording of the word, with a link that works before the answer.

A learner can read all of this in the page or in the browser's tools. How is the item of a recall card named in the lesson without giving the word, and how does the server find the item again when the answer comes?

## Considered options

- An opaque key in the fields the contract has, with the other places that name the word left out or changed. This is the option chosen.
- A new field for the opaque key, with `itemKey` made nullable. A response property that becomes nullable is a breaking change for oasdiff, and there would be two fields for the client to look at.
- The key lists of the activities left empty for a recall card. The client could then not tell that the cloze and the recall card practise the same word.

## Decision outcome

### The opaque key

A recall card names its item by an opaque key of the form `<language>:recall:<26 letters and digits>`, such as `fx:recall:jcdzcioxfrr33zvlnhc4bdstyi`. It has the form of an item key, so it fits the places in the contract where an item key is. The pack schema does not stop a pack from using the type `recall` in a key, but an item key with the same 26 characters as an opaque key is not a real risk. The routes that take an item key, such as `getWordCard`, do not know the opaque key.

The 26 characters are the first 128 bits of an HMAC-SHA256, in lower-case base32. The message is the learner's id, the lesson key and the item key, separated by line breaks. The key of the HMAC is derived from the session secret with `franca.platform.derive_key` and the label `franca recall keys`, as the key of the media links is. Without the secret, the opaque key cannot be worked out from the item key. The same word has another opaque key for another learner and in another lesson, so a list of keys made by one learner is no use to another. The code is in `server/src/franca/api/recall_keys.py`.

The key is the same each time the learner opens the lesson. It stays the same after a restart, and after a new pack version that keeps the item key. An answer saved on the device and sent later (story E05-004) can then be matched with the card the learner saw. The key is not tied to the lesson run, because the lesson is asked for before the run is started, and there is no run in the request of `getLesson`. Without a session secret, as in development, a random key is made when the service starts, as it is for the media links.

### How the server finds the item when the answer comes

No new field is needed in the answer routes. There is an `activityId` in the request of `submitAttempt`, and the activity's production targets are read from the pack version of the run. In the request of `answerReview`, the card is named by `cardId` and `exerciseKey`. For a route that is given an opaque key, the item is found with `RecallKeys.item_for`, by comparing the key with the opaque keys of the lesson's items for the learner.

### What the lesson has for a recall card

- The card's `itemKey` is the opaque key.
- In each activity of the lesson, the item is named by the same opaque key in `items` and `productionTargets`. The lists are sorted again after the change, because the place of the key in a list sorted by item key would tell where the word comes in the alphabet.
- The item is left out of `teaches`, `preteach`, `buildsOn` and `exposureOnly`. It is named in `newItems` of the end-of-lesson summary, after the learner has answered.
- The picture's description is in English alone (`alt.tl` is null). The English description is kept for screen readers. The cue is in English already, so nothing more is given away.
- `audio` is null. The recording of the word is in the result of the answer, in the new field `expectedAudio` of the slot's result, next to `expected`. It is given when `expected` is given: after a right answer, or after the answer rung.

### Media links

A media file is named by the SHA-256 of its content, and its link is `/api/v1/media/<sha256>?expires=…&signature=…`. Neither has a file name, so neither names the word. The file itself is the word spoken, and that is why the recording of a recall card is moved to the result of the answer.

### Reviews and the results of answers

- In `getReviewQueue`, a recall card has the same rules. `itemKey` and the content's `itemKey` are the opaque key of the item in the lesson the exercise comes from, which is the lesson in `exerciseKey`. The route is built in story E14-006.
- In the result of `submitAttempt`, a card in `scheduled` for a recall card answered wrong before the answer rung has the opaque key in place of the item key, so that the learner can try again without being given the word.

### Activity ids and prompts in the pack

The activity id is in the lesson, in the paths of the lesson run and in the exercise key of a review card. It cannot be made opaque without changing those paths. A recall card whose id or prompt has its answer in it is now refused by the pack builder, with the rule `answer-in-recall-card` (`franca.catalogue.pack_build`). The answer is an accepted answer, or the last part of a production target's item key, its lemma or text, or one of its forms. It has to be there as whole words, so `recall-zakje` is refused and `recall-zakjeswinkel` is not.

### Recognition cards and other activities

A recognition card shows the word as its cue, so it is not changed. It keeps its item key, its recording and the description of its picture in the course language. The content of the other activity types is not changed. Their key lists have the opaque key only where the item is on a recall card of the same lesson. The gaps of a cloze had no answers in the lesson before this change. If a lesson has a recognition card and a recall card for the same word, the recognition card shows the word, and the pack author decides which card comes first.

### What can still be seen

- The transcript of the input has the words of the story, the word of the card among them. That is the input the learner is meant to read before practising. The words of the transcript keep their item keys, so that their word cards can be opened. No key ties a word in the transcript to the recall card.
- `getUnitOverview` lists what each lesson of the unit teaches, with the labels. It is not changed by this record. Whether the words of recall cards are hidden in the unit overview as well is a question for the product owner, and it would be a separate story.
- A learner who writes down the opaque key after answering can match it in a redo of the same lesson. After this change, the answer cannot be read in the lesson, but a learner who keeps their own list of keys can still use it.

### The contract change

The change is additive. One response field is added, `expectedAudio` in `SlotResult`, which is in the results of `submitAttempt` and `answerReview`. The other changes are to descriptions and examples. No field is taken out, and no field changes its type or becomes nullable. There is no breaking change in the oasdiff result, so the API stays at `v1`. The meaning of `itemKey` on a recall card changes, from the item key to an opaque key. Of the routes that give recall cards, `getLesson` is built (story E04-002) and `getReviewQueue` is not built yet. The client does not read the `itemKey` of a retrieval card yet.

### Consequences

- In stories E07-001 and E05-003, `submitAttempt` and `answerReview` are built to these descriptions, with `expectedAudio`. In story E14-006, the review queue is built with the opaque keys.
- In story E05-004, answers saved offline can be matched by the opaque key, which is stable for the learner and the lesson.
- If the session secret is changed, the opaque keys change. An answer saved offline before the change is still matched by its activity or card, not by the key.
- Tests: `server/tests/test_recall_keys.py` for the keys. In `server/tests/catalogue/test_course_routes.py`, the answers of the fixture lesson's recall cards are read from the pack files by `test_no_recall_card_has_its_answer_in_the_lesson`, and none of them may be in the answer of `getLesson`. The pack builder rule is tested in `server/tests/catalogue/test_pack_build.py`.
