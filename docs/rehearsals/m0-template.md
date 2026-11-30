# M0 rehearsal on the owner's PC, YYYY-MM-DD

| | |
|---|---|
| Steps | `docs/m0-rehearsal.md` at commit `<commit>` |
| Release before the update | `<version>` |
| Release after the update | `<version>` |
| Recorded by | Claude, from the report and the notes the owner pasted in the chat |

## Results

Each result is passed, failed or not done. A failed or skipped check has a note with the reason.

| Step | What was checked | Result | Note |
|---|---|---|---|
| 5 | The Franca check on healthchecks.io is up, with a recent ping | | |
| 6 | The test message from healthchecks.io arrived through ntfy | | |
| 7 | The checks on the dashboard are green | | |
| 9 to 12 | Update on request: the result, and Franca opens on the phone afterwards | | |
| Rollback | The snapshot from before the update is listed in the report | | |
| Rollback | The update rehearsal in the pipeline passed for this release (Container bundle job, run `<run id>`) | | |
| 13 | Backup on request | | |
| 14 | Restore test on request, with the app started on the restored copy | | |
| 17 and 19 | The alerts came when the app was stopped, and the resolved messages after it was started | | |
| 18 to 20 | Restore: the Rehearsal passkey was gone after the restore, and the other passkeys were there | | |
| 25 | Franca opened on the phone after a restart, with nobody signed in to Windows | | |
| 26 | The heartbeat arrived on healthchecks.io after the restart | | |
| Report | The containers started after Windows started, and the scheduled task was running | | |

## Report

```text
<the report from Get-FrancaReport.cmd>
```

## Problems found

<none, or one line for each problem, with the issue or pull request that deals with it>
