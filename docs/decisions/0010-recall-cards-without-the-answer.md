---
status: accepted
date: 2026-12-01
decision-makers: lead session
---

# Recall cards without the answer in the lesson

This record is for story E04-006. The lead session accepted it on 1 December 2026.

## Context and problem statement

A recall card has a cue in English, and the learner types the word in the course language. In the review of pull request #82, it was found that the response of `getLesson` has the word in it before the learner answers:

- The card's `itemKey`, such as `fx:lexeme:zakje`, ends in the word.
- The lesson's `teaches` list has the word as its label, with the key.
- The `items` and `productionTargets` lists of the card, and of other activities in which the word is practised, have the key.
- The card's picture has a description in the course language, which can name the word.
- The card's `audio` is the recording of the word, with a link that can be opened before the answer.

A learner can read all of this in the page or in the browser's tools. How is the item of a recall card named in the lesson without giving the word, and how does the server find the item again when the answer comes?

## Considered options

- An opaque key in the fields the contract has, with the other places that name the word left out or changed. This is the option chosen.
- A new field for the opaque key, with `itemKey` made nullable. A response property that becomes nullable is a breaking change for oasdiff, and there would be two fields for the client to look at.
- The key lists of the activities left empty for a recall card. The client could then not tell that the cloze and the recall card are for the same word.

## Decision outcome

### The opaque key

On a recall card, the item is named by an opaque key of the form `<language>:recall:<26 letters and digits>`, such as `fx:recall:jcdzcioxfrr33zvlnhc4bdstyi`. It has the form of an item key, so it fits the places in the contract where an item key is. The pack schema allows the type `recall` in an item key, but an item key with the same 26 characters as an opaque key is not a real risk. No item has an opaque key as its item key, so a route that takes an item key, such as `getWordCard`, finds nothing for one.

The 26 characters are the first 128 bits of an HMAC-SHA256, in lower-case base32. The message is the learner's id, the lesson key and the item key, separated by line breaks. 128 bits is enough, because a guess is right once in 2^128 tries, and two items of a lesson are very unlikely to get the same key for a learner. The key of the HMAC is derived from the session secret with `franca.platform.derive_key` and the label `franca recall keys`. The key of the media links is derived in the same way under its own label, so the two keys are different. Without the secret, the opaque key cannot be worked out from the item key. The same word has another opaque key for another learner and in another lesson, so a list of keys made by one learner is no use to another. The code is in `server/src/franca/api/recall_keys.py`.

The key stays the same when the learner opens the lesson again. It stays the same after a restart, and after a new pack version that keeps the item key. A lesson saved on the device for offline use (story E05-004) then keeps its keys. The key is not tied to the lesson run, because the lesson is asked for before the run is started, and there is no run in the request of `getLesson`. Without a session secret, as in development, a random key is made when the service starts, as it is for the media links.

### How the server finds the item when the answer comes

No new field is needed in the answer routes. There is an `activityId` in the request of `submitAttempt`, and the activity's production targets are read from the pack version of the run. In the request of `answerReview`, the card is named by `cardId` and `exerciseKey`. No route is given an opaque key yet. When one is, the item is found with `RecallKeys.item_for`, by comparing the key in constant time with the opaque keys of the lesson's items for the learner. A key that matches none of them is answered with 404. A key made for another learner does not match, because the learner's id is part of the key.

### What the lesson has for a recall card

- The card's `itemKey` is the opaque key.
- In the activities of the lesson, the item is named by the same opaque key in `items` and `productionTargets`. The lists are sorted again after the change, because the place of the key in a list sorted by item key would show where the word comes in the alphabet. An opaque key starts with `<language>:recall:`, so its place in the sorted list shows nothing about the word.
- The item is left out of `teaches`, `preteach`, `buildsOn` and `exposureOnly`. It is in `newItems` of the end-of-lesson summary, after the learner has answered.
- The picture's description is in English alone (`alt.tl` is null). The English description is kept for screen readers. The cue is in English already, so nothing more is given away.
- `audio` is null. The recording of the word is in the result of the answer, in the new field `expectedAudio` of the slot's result, next to `expected`. It is given when `expected` is given, after a right answer or after the answer rung.

### Media links

A media file is named by the SHA-256 of its content, and its link is `/api/v1/media/<sha256>?expires=…&signature=…`. Neither has a file name, so neither names the word. The file itself is the word spoken, and that is why the recording of a recall card is moved to the result of the answer.

### Reviews and the results of answers

- In `getReviewQueue`, a card whose exercise is a recall card has the same rules. `itemKey` and the content's `itemKey` are the opaque key of the item in the lesson the exercise comes from, which is the lesson in `exerciseKey`. The route is built in story E14-006.
- In the result of `submitAttempt`, a card in `scheduled` for an item that a recall card of the lesson asks for has the opaque key in place of the item key, whichever activity was answered. In the fixture lesson, the cloze comes before the recall card and has the same word as a production target, so the result of the cloze would otherwise name the word. The end-of-lesson summary has the item key.

### Activity ids and prompts in the pack

The activity id is in the lesson and in the paths of the lesson run, and it is part of the exercise key of a review card. It cannot be made opaque without changing those paths. A recall card whose id or prompt has its answer in it is now refused by the pack builder, with the rule `answer-in-recall-card` (`franca.catalogue.pack_build`). The answer is any of these:

- an accepted answer of the card
- the lemma or text of a production target, or one of its forms
- the last part of a production target's item key

The answer has to be there as whole words, so `recall-zakje` is refused and `recall-zakjeswinkel` is not. An apostrophe inside a word is part of the word, so the Dutch short form `'t` is not found in the English "don't". The problem line says whether an accepted answer or a production target was found, without the pack's text.

### Recognition cards and other activities

A recognition card shows the word as its cue. It keeps its recording and the description of its picture in the course language. It keeps its item key as well, unless the lesson has a recall card for the same word. Then it has the same opaque key as the recall card, so that the client can see that the two cards are for the same word. Its cue still shows the word, and the pack author decides which card comes first.

The content of the other activity types is not changed. Their key lists have the opaque key only where the item is on a recall card of the same lesson. The gaps of a cloze had no answers in the lesson before this change.

### What can still be seen

- The transcript of the input has the words of the story, the word of the card among them. That is the input the learner is meant to read before practising. The words of the transcript keep their item keys, so that their word cards can be opened. No key in the transcript is the opaque key, but the word's item key is in the transcript and in none of the lesson's lists, so a learner who compares them in the browser's tools can find it. Taking the key out of the transcript would take the word card away from the input, so it is left as it is.
- The picture of the card has the same content hash as the picture on the word card, so a learner who opens the word cards of the lesson's words can match the picture.
- `getUnitOverview` lists what each lesson of the unit teaches, with the labels, and this record does not change it. The unit overview shows the unit's words on purpose, before and after the lesson, so that the learner can see what the unit is about and look back at it. The leak that this story closes is the one inside a card that the learner is answering.
- A learner who writes down the opaque key after answering can match it in a redo of the same lesson. After this change, the answer cannot be read in the lesson, but a learner who keeps their own list of keys can still use it.

### The contract change

The change is additive. One response field is added, `expectedAudio` in `SlotResult`, which is in the results of `submitAttempt` and `answerReview`. The other changes are to descriptions and examples. No field is taken out, and no field changes its type or becomes nullable. The card's `audio` and the picture's `alt.tl` are null on a recall card now, but both could be null before, so a client has to handle null there already. There is no breaking change in the oasdiff result, so the API stays at `v1`. The meaning of `itemKey` on a recall card changes, from the item key to an opaque key. Of the routes that give recall cards, `getLesson` is built (story E04-002) and `getReviewQueue` is not built yet. The client does not read the `itemKey` of a retrieval card yet.

### Consequences

- In stories E07-001 and E05-003, `submitAttempt` and `answerReview` are built to these descriptions, with `expectedAudio` and the opaque keys in `scheduled`. In story E14-006, the review queue is built with the opaque keys.
- In story E05-004, an answer saved offline names its activity or its card, not the opaque key, so it is still matched after a change of the session secret. The opaque keys change with the secret, and the device has to fetch the lesson again to get the new ones.
- The keys are tested in `server/tests/test_recall_keys.py`, and the pack builder rule in `server/tests/catalogue/test_pack_build.py`.
- In `server/tests/catalogue/test_course_routes.py`, the test `test_no_recall_card_has_its_answer_in_the_lesson` reads from the pack files what would give the answer of the fixture lesson's recall card away. None of it may be in the response of `getLesson`. The test reads the accepted answers and these fields of the card's word:
  - the item key
  - the lemma and the forms
  - the picture description in the course language
  - the content hash of the recording
