---
status: proposed
date: 2026-11-29
decision-makers: product owner
---

# How long a sign-in lasts

## Context and problem statement

After a learner signs in, the browser is given a session cookie. Until now the session ended 30 days after it was last used, and each use moved the end 30 days further, so a session that was used once a month never ended. Someone who copied the cookie once could keep using it.

OWASP ASVS 5.0 at level 2 asks for an inactivity timeout and an absolute session lifetime, both written down, with a reason for any difference from NIST SP 800-63B (7.1.1, 7.3.1 and 7.3.2). It asks the same for the time between sign-ins with an outside provider such as Google (7.6.1). For authenticator assurance level 2, NIST SP 800-63B-4 says that the overall timeout should be no more than 24 hours and the inactivity timeout no more than 1 hour. At level 1 it says that the overall timeout should be no more than 30 days, and an inactivity timeout is optional.

How long should a session last?

## Considered options

- A: NIST's figures for level 2 (1 hour without use, 24 hours in all)
- B: 30 days without use and 90 days in all
- C: 30 days without use and no limit in all (how it was)

## Decision outcome

Option B. A session ends 30 days after it was last used, and 90 days after the sign-in at the latest, however often it is used. Then the learner signs in again. The 90 days are also the longest time between two sign-ins with Google.

Franca is used on the learners' own devices, over the owner's private network (Tailscale), by a few people the owner knows. A learner studies a little on most days. With option A they would sign in every day, and many times a day after a break of an hour, which would put people off daily study. The risk that NIST's figures are meant for, a shared or public computer on the open internet, is small here: Franca is not reachable from the internet, and each device is signed in to the owner's tailnet.

The difference from NIST's level 2 figures is made up for in these ways:

- Some steps need a sign-in in the last 15 minutes: adding or removing a passkey, making new recovery codes, signing out other devices, inviting a learner, withdrawing an invitation, and disabling or enabling a learner (ASVS 7.5.1 and 7.5.2). The last three were added on 1 December 2026 (decision record [0008](0008-learner-routes.md)).
- On the "Your devices" page the learner can see their sessions and sign out the ones they do not recognise.
- When a learner is disabled, all of their sessions are ended, and they stay ended if the learner is enabled again. The owner disables and enables learners on the Settings page (story E02-008, 1 December 2026). A learner who is disabled in the database by hand has their sessions ended the next time one of them is used.
- The session cookie cannot be read by scripts on the page and is not sent with requests that other sites start. Only a hash of the token is stored.

### Consequences

- A learner who uses Franca every day signs in again about every three months.
- The browser's cookie ends when the session ends, so a browser does not keep an old cookie.
- A session that was signed out or has expired is deleted with the name of the browser and system it was used on. This happens at the first sign-in that is more than 30 days after the session ended. The newest session is kept until there is a newer one, so that its number is not given to a new session, because the audit log names ended sessions by number.
- The comment on `identity_auth_session` in `contracts/db/tables.sql` names only the 30 days. It is to be brought up to date in the next change to the database contract, with a CHECK that `expires_at` is no later than 90 days after `created_at`. In the same change, the view `retention_expired` is to list an ended session as due 30 days after it ended, not on the day it ended.
- Changed on 30 November 2026 (story E02-012): the view `retention_expired` lists an ended session as due 30 days after it ended (migration 0005), and the comment on `identity_auth_session` names both limits, so that the database contract says what the server does. The CHECK on the 90 days is not added yet, because SQLite can add it only by building the table again. The API contract now describes the 403 answer with the detail `sign-in-again` for the steps that need a sign-in in the last 15 minutes, so that the client can be written from the contract.
- Changed on 2 December 2026 (story E02-014): the 90 days are checked by the database as well. An `expires_at` later than 90 days after `created_at` is refused by a CHECK on `identity_auth_session` (migration 0010). A session from before this decision with an end later than the limit is ended at the limit by the migration, and no session is deleted. The server had refused those sessions from the limit on, so a learner does not notice the change. The newest session and any session that a claimed handover names are left out of the view `retention_expired`, because the server keeps both.
- If Franca is ever reachable from the internet, or used on shared computers, this decision is to be looked at again.
