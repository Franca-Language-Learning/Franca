---
status: accepted
date: 2026-12-01
decision-makers: lead session
---

# Recall cards without the answer in the lesson

This record is for story E04-006. The lead session accepted it on 1 December 2026. It was extended for story E04-008 on 2 December 2026, for the answers of gaps and for review cards. The parts added for E04-008 say so, and the lead session accepts them with the pull request of that story.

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

### Words typed in a gap (story E04-008)

The accepted answers of a cloze, and of any other activity with gaps, were left out of the lesson before E04-006. The word that goes in the gap was still named in the same ways as the word of a recall card. Its item key was in `items` and `productionTargets` of the activity, and its label was in `teaches`. In a lesson with a cloze and no recall card, the answer of the gap could be read.

There is nothing in the pack about which item goes in which gap. A production target of an activity is something that the learner has to produce, and in an activity with gaps the learner produces nothing but what is typed in the gaps. So a production target of an activity with gaps that is a word, a sense or a chunk is taken to be the answer of a gap. It is hidden in the same way as the word of a recall card:

- It has the opaque key of the same scheme, made with the same key, so the word has one key in a lesson with a cloze and a recall card for it.
- The lists of keys of the activities are sorted again.
- It is left out of `teaches`, `preteach`, `buildsOn` and `exposureOnly`.
- A recognition card for the word has the opaque key, as for the word of a recall card.

A grammar point that is a production target of a gap keeps its key. The key names the rule, such as `fx:grammar:niet-geen`, which the rule card of the lesson shows, and the rule card is opened by that key. The rule is about both words of the choice, so its key does not say which one goes in the gap.

These parts of the cloze were checked as well:

- The content of a cloze has the text of the sentence, the English of the sentence and the gaps with their help rungs. It has no item key, no picture and no recording.
- A gap is a segment with its number and no text, so the length of the answer is not given. Nothing in the lesson is in an order that comes from the answer.
- The English of the sentence is the cue of the cloze, so it has the English of the word on purpose.
- The text of the sentence is written by the pack author and is meant to be seen. The pack builder does not look for the answer in it, because an exercise on the forms of a word can show one form and ask for another.

The code is in `server/src/franca/api/catalogue.py` (`gap_targets` and `without_hidden_answers`).

### Media links

A media file is named by the SHA-256 of its content, and its link is `/api/v1/media/<sha256>?expires=…&signature=…`. Neither has a file name, so neither names the word. The file itself is the word spoken, and that is why the recording of a recall card is moved to the result of the answer.

### Reviews and the results of answers

- In `getReviewQueue`, a card for an item hidden in the lesson of its exercise has the opaque key of the item in that lesson, which is the lesson in `exerciseKey`. That is the word of a recall card and a word typed in a gap (E04-008). A card whose exercise is a cloze then has the opaque key when its item is the gap's answer. A grammar card reviewed with the same cloze keeps the key of its grammar point. On a recall card, the content's `itemKey` is the opaque key too.
- The review queue is not built yet (story E14-006). The function `review_exercise` in `server/src/franca/api/reviews.py` gives the item key, the instruction and the exercise of a review card, from the lesson as `getLesson` gives it to the learner (E04-008). The same words are then hidden on the card as in the lesson. The queue is built on this function in E14-006.
- In the result of `submitAttempt`, a card in `scheduled` for an item hidden on a card of the lesson has the opaque key in place of the item key, whichever activity was answered. The end-of-lesson summary has the item key.

### Activity ids and prompts in the pack

The activity id is in the lesson and in the paths of the lesson run, and it is part of the exercise key of a review card. It cannot be made opaque without changing those paths. A recall card whose id or course-language prompt has its answer in it is now refused by the pack builder, with the rule `answer-in-recall-card` (`franca.catalogue.pack_build`). The answer is any of these:

- an accepted answer of the card
- the lemma or text of a production target, or one of its forms
- the last part of a production target's item key

The answer has to be there as whole words, so `recall-zakje` is refused and `recall-zakjeswinkel` is not. An apostrophe inside a word is part of the word, so the Dutch short form `'t` is not found in a word like "don't". The problem line says whether an accepted answer or a production target was found, without the pack's text.

The id and the prompt in the course language (`prompt.tl`) are looked at, and the English prompt (`prompt.en`) is not. The learner reads the English instruction as English, so a word in it that is spelled like the answer, such as "in" in "Fill in the gap", does not give the Dutch answer away. This was decided in the review of story E04-008, and it applies to `answer-in-recall-card` as well.

For story E04-008 there are these rules as well, and the words are found in the same way.

- `answer-in-gap-activity`: an activity with gaps whose id or course-language prompt has the answer of one of its gaps. The answer is an accepted answer of a gap, or a production target that is a word or a chunk, written in one of the ways listed above. A prompt that lists the choices of a gap, such as two articles, is refused too, because it has the answer in it.
- `word-hidden-elsewhere`: an activity whose id or course-language prompt names a word hidden on another card of the same lesson. The ids and prompts of a lesson are all in the response of `getLesson`, so a word hidden on one card cannot be named by another. The words are the answers of the recall cards and the production targets of the activities with gaps that are words or chunks. The accepted answers of a gap are not looked for in other activities, because the answer of a grammar gap, such as an article, is a word that ordinary prompts have in them. For the same reason, a word with a closed part of speech, such as a pronoun, an article, a preposition or an auxiliary, is not looked for in other activities, and it is looked for in the id and prompt of its own card. A recognition card may name the word that it shows as its cue. An activity with a recording is given to the learner as media and not as gaps, so it hides no word. The problem line has the id of the card on which the word is hidden.

### Recognition cards and other activities

A recognition card shows the word as its cue. It keeps its recording and the description of its picture in the course language. It keeps its item key as well, unless the lesson has a recall card for the same word. Then it has the same opaque key as the recall card, so that the client can see that the two cards are for the same word. Its cue still shows the word, and the pack author decides which card comes first.

The content of the other activity types is not changed. Their key lists have the opaque key only where the item is hidden on a card of the same lesson.

### What can still be seen

- The transcript of the input has the words of the story, the word of the card among them. That is the input the learner is meant to read before practising. The words of the transcript keep their item keys, so that their word cards can be opened. No key in the transcript is the opaque key, but the word's item key is in the transcript and in none of the lesson's lists, so a learner who compares them in the browser's tools can find it. Taking the key out of the transcript would take the word card away from the input, so it is left as it is.
- The picture of the card has the same content hash as the picture on the word card, so a learner who opens the word cards of the lesson's words can match the picture.
- `getUnitOverview` lists what each lesson of the unit teaches, with the labels, and this record does not change it. The unit overview shows the unit's words on purpose, before and after the lesson, so that the learner can see what the unit is about and look back at it. The leak that this story closes is the one inside a card that the learner is answering.
- The text of a cloze can have another form of the word in the gap, and its English sentence has the English of the word. Both are written by the pack author.
- `teaches` has fewer words than before, because most words that a lesson teaches are practised in a gap or on a recall card. The words are in `newItems` of the end-of-lesson summary.
- `preteach` loses a word that is typed in a gap later in the lesson, and those are the words that pre-teaching is for. The story that builds the pre-teaching step has to decide how such a word is shown before the input.
- A learner who writes down the opaque key after answering can match it in a redo of the same lesson. After this change, the answer cannot be read in the lesson, but a learner who keeps their own list of keys can still use it.

### The contract change

The change is additive. One response field is added, `expectedAudio` in `SlotResult`, which is in the results of `submitAttempt` and `answerReview`. The other changes are to descriptions and examples. No field is taken out, and no field changes its type or becomes nullable. The card's `audio` and the picture's `alt.tl` are null on a recall card now, but both could be null before, so a client has to handle null there already. There is no breaking change in the oasdiff result, so the API stays at `v1`. The meaning of `itemKey` on a recall card changes, from the item key to an opaque key. Of the routes that give recall cards, `getLesson` is built (story E04-002) and `getReviewQueue` is not built yet. The client does not read the `itemKey` of a retrieval card yet.

The change for story E04-008 is in descriptions and in one example of the lesson. No field is added or taken out, and there is no breaking change in the oasdiff result. The meaning of `itemKey` in `getReviewQueue` and `scheduled`, and of the key lists of the activities, is wider, and includes the words typed in gaps.

### Consequences

- In stories E07-001 and E05-003, `submitAttempt` and `answerReview` are built to these descriptions, with `expectedAudio` and the opaque keys in `scheduled`. In story E14-006, the review queue is built with the opaque keys.
- In story E05-004, an answer saved offline names its activity or its card, not the opaque key, so it is still matched after a change of the session secret. The opaque keys change with the secret, and the device has to fetch the lesson again to get the new ones.
- The keys are tested in `server/tests/test_recall_keys.py`, and the pack builder rules in `server/tests/catalogue/test_pack_build.py`.
- A pack that was built before E04-008 can be refused by the two new rules. The Dutch pack has to be built again to find out.
- In `server/tests/catalogue/test_course_routes.py`, the test `test_no_recall_card_has_its_answer_in_the_lesson` reads from the pack files what would give the answer of the fixture lesson's recall card away. None of it may be in the response of `getLesson`. The test reads the accepted answers and these fields of the card's word:
  - the item key
  - the lemma and the forms
  - the picture description in the course language
  - the content hash of the recording
- In the same file, `test_no_cloze_has_its_answer_in_the_lesson` reads the accepted answers of the fixture cloze and the same fields of its production targets that are words. None of it may be in the lesson, with the recall card and without it. `test_no_review_card_has_its_answer` makes the review cards of the fixture lesson's word with `review_exercise`, one for each card on which the word is hidden, and checks them in the same way (E04-008).
