# The M0 rehearsal on your PC

Before milestone M0 is finished, an update and the restore of a backup have to be tried on the PC that runs Franca. Franca also has to start again after a restart when nobody signs in to Windows (story E01-019). These steps are for that rehearsal. They take about an hour and a half. At the end you paste a short report into the chat with Claude, and Claude keeps the record in `docs/rehearsals/`.

## What the rehearsal changes

In the restore part, you make a backup and then make one change to your passkeys in Franca. Then you put the backup back, and that change is undone. Everyone is signed out by the restore, so you and the other learners sign in again afterwards. Nothing else is lost.

## Before you start

1. Franca has to be installed on the PC with `docs/installing-franca.md`. On your phone, open Franca and check that you can sign in.
2. Open https://github.com/Franca-Language-Learning/Franca/releases and download `franca-installer.zip` of the latest release.
3. Right-click the file, choose **Extract All** and click **Extract**. Keep the folder that opens, because you need the file `Get-FrancaReport.cmd` in it at the end. If the folder has no such file, the latest release is older than these steps. Ask Claude in the chat for a new release, and do steps 2 and 3 again when it is listed.
4. Tell the other learners not to use Franca for the next hour and a half. During the restore, everyone is signed out, and anything they do in that time is lost.
5. Do the rehearsal in the daytime. The nightly update and backup are between 3 and 6 in the morning.

## Heartbeat and alerts

6. On a computer, open https://healthchecks.io and sign in. Click the Franca check. Check that its status is **up**, and that the time of the last ping is a few minutes ago.
7. At the top of the page, click **Integrations**. Click **Test!** beside the ntfy integration. Check that the test message arrives on your phone.
8. On the PC, open http://127.0.0.1:8081 in a browser. Check that all the checks are green. Write down the name of any check that is red.

## Update

9. Right-click the Start button and choose **Terminal (Admin)**. In that window, type these two commands, each followed by Enter:

   ```
   wsl -d Franca -u root
   cd /opt/franca
   ```

10. Start the update now, instead of waiting for the night:

    ```
    docker compose exec updater python /app/franca_updater.py --once
    ```

    This can take up to 10 minutes. Leave the window open until it has finished. At the end, there is a line that starts with `{"result":`.
11. Look at the word after `"result":` in that line:
    - `installed`: the newest release is installed. Go to step 13.
    - `up-to-date`: Franca has the newest release already. It may have been installed by the nightly update. Go to step 12.
    - `rolled-back`: the new release did not start, and the release that was running before was put back with its data. That is a rollback. Copy the output into the chat with Claude, and go to step 13.
    - `rollback-failed`: the new release did not start, and putting back the old release failed too. Franca may not be running. Copy the output into the chat with Claude, and stop here.
    - any other word: nothing was changed, and the release that Franca had is still running. Copy the output into the chat with Claude, and go to step 14.
12. In the chat, ask Claude for a release for the rehearsal. When the new version is listed on the releases page, do steps 10 and 11 again.
13. On your phone, open Franca. Check that it opens and that you are still signed in.

## Rollback

There is no safe way to make an update fail on purpose on your PC. Only releases signed by Franca's release workflow are installed, so a failing update would need a broken release on the releases page. The rollback is rehearsed in the pipeline with real containers instead, and Claude adds that result to the record.

On your PC, the report at the end lists the copy of the database that was taken before the update in step 10. In a rollback, that copy is put back. There is nothing for you to do in this part.

## Restore

In this part you make a backup, and a few minutes later you put it back. If you have to stop part of the way through, read "If you stop part of the way" at the end of these steps first.

14. In the Terminal window, make a backup now:

    ```
    docker compose run --rm backup python /app/franca_backup.py backup
    ```

    There is a line with `"result": "backed-up"` when it worked. If it says `backup-failed`, copy the output into the chat with Claude, and go to step 24.
15. Test the new backup in a scratch folder. Franca's data is not changed by this test.

    ```
    docker compose run --rm backup python /app/franca_backup.py restore-test
    ```

    This can take up to 15 minutes. There is a line with `"result": "restore-test-passed"` when it worked. If it says `restore-test-failed`, copy the output into the chat with Claude, and go to step 24.
16. On your phone, open Franca and choose **Your passkeys**. What you do next depends on the list.
    - If the page says "You have no passkeys yet": in the box **Name for the passkey**, type `Rehearsal`. Tap **Add a passkey** and follow the steps on the phone. Check that **Rehearsal** is now in the list. After the restore, it should be gone.
    - If there are passkeys in the list: write down the name of the first one. Tap **Remove…** beside it, then tap **Remove** followed by its name. Check that it is no longer in the list. After the restore, it should be back. If you are signed out after this, sign in again with Google.
17. If Franca says that you signed in more than 15 minutes ago, tap **Sign in again** and sign in with Google. Then choose **Your passkeys** and do step 16 again.
18. In the Terminal window, stop the app:

    ```
    docker compose stop app
    ```

    The output ends with a line that says `Stopped`. Franca is now stopped until step 21.
19. Wait for the alerts Franca/App and Franca/Signed-in API on your phone. They come after about three minutes. If none has come after 10 minutes, write that down and go on.
20. Put back the backup from step 14:

    ```
    docker compose run --rm backup python /app/franca_backup.py restore-latest
    ```

    Leave the window open until it has finished. There is a line with `"result": "restored"` when it worked. If it says `refused`, the app is still running. Do step 18 again, then this step. If it says `restore-failed`, nothing was changed. Copy the output into the chat with Claude, and go on with the next step.
21. Start the app again:

    ```
    docker compose up -d app
    ```

    The output ends with a line that says `Started`. A few minutes later, a "resolved" message for each alert from step 19 arrives on your phone.
22. On your phone, open Franca. You are signed out, so sign in with Google. Choose **Your passkeys**.
    - If you added **Rehearsal** in step 16, check that it is no longer in the list.
    - If you removed a passkey in step 16, check that it is back in the list.

    If the list is the same as after step 16, the restore did not work. Write that down, and skip step 23.
23. If you added **Rehearsal** in step 16, delete it on the phone too. It no longer works, because Franca's data is from before you added it.
    - On an iPhone, open the **Passwords** app. On Android, open **Google Password Manager**.
    - Look for Franca's address. The phone does not show the name Rehearsal.
    - If there is one passkey for Franca's address, delete it. If there are more, do not delete any of them, and ask Claude in the chat.

    If you removed a passkey in step 16, there is nothing to do on the phone, because that passkey works again.
24. Close the Terminal window.

## Restart without a sign-in

25. Click the Start button, then the power button, then **Restart**. When the sign-in screen appears, do not sign in.
26. Wait five minutes.
27. On your phone, open Franca. Write down whether it opens.
28. On healthchecks.io, open the Franca check. Check that the time of the last ping is after the restart. If a "Franca is DOWN" message came, write that down.
29. Sign in to Windows.

## The report

30. In the folder from step 3, double-click `Get-FrancaReport.cmd`. If a message about allowing the app to make changes appears, click **Yes**. Nothing on the PC is changed by the report.
31. Wait until the report appears with the message "The report is copied". This takes up to a minute.
32. In the chat with Claude, paste the report with Ctrl+V. Below it, write what you saw at steps 6, 7, 8, 11, 13, 16, 19, 21, 22, 27 and 28.

## If something goes wrong

- If Franca does not open at step 27, sign in to Windows and do steps 30 to 32. Write in the chat that Franca did not open. Do not change anything else.
- If the report stops with "The Franca system did not answer", open **Task Scheduler** on the PC and check that the task **Franca** is listed with the status **Running**. Copy the message into the chat.

## If you stop part of the way

- While step 10, 14, 15 or 20 is running, do not close the Terminal window. If it is closed part of the way, Franca can be left stopped. If that happens, ask Claude for help.
- If you stop between step 16 and step 18, the change to your passkeys stays. A **Rehearsal** passkey works, and you can keep it or remove it under **Your passkeys**. If you removed a passkey, sign in with Google and add it again under **Your passkeys**.
- If you stop between step 18 and step 21, do step 21 first. Until then Franca is stopped, and a restart of the PC does not start it again.
- If you stop between step 21 and step 23, do steps 22 and 23 when you can.
- At any other point, nothing has to be put right. To do a part again later, start at its first step.
