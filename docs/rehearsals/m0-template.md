# M0 rehearsal on the owner's PC, YYYY-MM-DD

| | |
|---|---|
| Steps | `docs/m0-rehearsal.md` at commit `<commit>` |
| Release before the update | `<version>` |
| Release after the update | `<version>` |
| Recorded by | Claude, from the report and the notes the owner pasted in the chat |

## Results

The result is passed or failed. A step that was skipped has "not done" as its result. A failed or skipped step has a note with the reason.

| Step | What was checked | Result | Note |
|---|---|---|---|
| 6 | The Franca check on healthchecks.io is up, with a recent ping | | |
| 7 | The test message from healthchecks.io arrived through ntfy | | |
| 8 | The checks on the dashboard are green | | |
| 10 to 13 | Update on request: the result, and Franca opens on the phone afterwards | | |
| Rollback | The snapshot from before the update is listed in the report | | |
| Rollback | The update rehearsal in the pipeline passed for this release (Container bundle job, run `<run id>`) | | |
| 14 | Backup on request | | |
| 15 | Restore test on request, with the app started on the restored copy | | |
| 19 and 21 | The alerts came when the app was stopped, and the resolved messages after it was started | | |
| 16, 20 and 22 | Restore: the passkey change from step 16 was undone (Rehearsal added and then gone, or a passkey removed and then back) | | |
| 27 | Franca opened on the phone after a restart, with nobody signed in to Windows | | |
| 28 | The heartbeat arrived on healthchecks.io after the restart | | |
| Report | The containers started after Windows started, and the scheduled task was running | | |

## Report

```text
<the report from Get-FrancaReport.cmd>
```

## Problems found

<none, or one line for each problem, with the issue or pull request that deals with it>
