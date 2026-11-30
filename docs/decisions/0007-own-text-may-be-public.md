---
status: accepted
date: 2026-11-30
decision-makers: product owner
---

# Franca's own writing may be public

## Context and problem statement

Decision record [0001](0001-public-code-private-content.md) keeps the code in a public repository and the content in a private one, `franca-content`. Since then, the notes for developers have said that no course text may be in the public repository, not even as an example in a test. That rule also covered text written for Franca, such as Dutch example sentences and IPA transcriptions written from the design notes.

The content guard compares files with fingerprints that are made from `franca-content`. Text written for Franca outside that repository has no fingerprint, so the guard does not find it. On 30 November 2026 the product owner checked draft commits with such text, and the guard found nothing.

Which text has to be kept out of the public repository?

## Considered options

- A: Franca's own writing may be public, and the material taken from the owner's sources stays in the private repository
- B: all course text stays in the private repository, and the guard gets a check for Dutch text and IPA transcriptions

## Decision outcome

The product owner chose option A on 30 November 2026. This record amends decision record 0001.

- Text written for Franca may be in the public repository, such as Dutch course text and IPA transcriptions.
- Material taken from the owner's sources, which are his books and the other material in `franca-content`, stays in the private repository.
- A paraphrase that is close to a source is treated as source material, so it stays in the private repository as well. Whether a text is close to a source is decided in the content session that writes it. If that is not clear, the text is kept in `franca-content`.
- The fingerprints are made from `franca-content`, and a line copied from it is refused by the guard ([repository-split.md](../repository-split.md)). This holds for any text in `franca-content`, whoever wrote it, so a line copied from a real language pack is refused as well.

### Consequences

- The guard has no check for Dutch text or transcriptions. Its other rules are not changed. A real language pack is still refused, and so are pictures and sound.
- The guard cannot find source material that has no fingerprint. A paraphrase has none, because its lines are not the lines in `franca-content`. Text from one of the owner's sources that is not in `franca-content`, such as a book that has not been added to it yet, has none either. Keeping that text out of the public repository is up to the people who write the content.
- With option B, text that may be public would have been refused, such as the screen names of the Dutch interface, and the files that have them would have needed a list of exceptions.
