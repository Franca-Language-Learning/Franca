# The M0 rehearsal on your PC

For milestone M0, an update, a rollback and a restore have to be rehearsed on the PC that runs Franca, and Franca has to start again after a restart without anyone signing in to Windows (story E01-019). These steps are for that rehearsal. They take about an hour and a half. At the end you paste a short report into the chat with Claude, and Claude keeps the record in `docs/rehearsals/`.

## Before you start

1. Install Franca with `docs/installing-franca.md`, and check that you can sign in on your phone.
2. Open https://github.com/Franca-Language-Learning/Franca/releases, download `franca-installer.zip` of the latest release, right-click it, choose **Extract All** and click **Extract**. Keep the folder open. The file `Get-FrancaReport.cmd` that you need at the end is in it. The package of v0.1.0 does not have it yet.
3. Tell the other learners not to use Franca for the next hour and a half. During the restore, everyone is signed out, and anything they do in that time is lost.
4. Do the rehearsal in the daytime. The nightly update and backup are between 3 and 5 in the morning.

## Heartbeat and alerts

5. On a computer, open https://healthchecks.io and sign in. Click the Franca check. Check that its status is **up**, and that the time of the last ping is a few minutes ago.
6. At the top of the page, click **Integrations**. Click **Test!** beside the ntfy integration. Check that the test message arrives on your phone.
7. On the PC, open http://127.0.0.1:8081 in a browser. Check that the last result of each check is green. Write down the name of any check that is red.

## Update

8. Right-click the Start button and choose **Terminal (Admin)**. In that window, type these two commands, each followed by Enter:

   ```
   wsl -d Franca -u root
   cd /opt/franca
   ```

9. Start the update now, instead of waiting for the night:

   ```
   docker compose exec updater python /app/franca_updater.py --once
   ```

   This can take up to 10 minutes. The last line of the output has `"result"` in it.
10. Look at the word after `"result"`:
    - `installed`: the newest release is installed. Go to step 12.
    - `up-to-date`: Franca has the newest release already. The nightly update may have installed it. Go to step 11.
    - `rolled-back`: the new release did not start, and the release that was running and its data were put back. That is a rollback. Copy the output into the chat with Claude, and go to step 13.
    - any other word: copy the output into the chat with Claude, and stop here. The release that Franca had is still running.
11. In the chat, ask Claude for a release for the rehearsal. When the new version is listed on the releases page, do step 9 again.
12. On your phone, open Franca. Check that it opens and that you are still signed in.

## Rollback

There is no safe way to make an update fail on purpose on your PC. The updater installs only releases that Franca's release workflow has signed, so a failing update would need a broken release on the releases page. The rollback is rehearsed in the pipeline with real containers instead, and Claude adds that result to the record.

On your PC, the report at the end lists the copy of the database that was taken before the update in step 9. That copy is what a rollback puts back. There is nothing for you to do in this part.

## Restore

In this part you make a change in Franca after a new backup, and then put the backup back. The change is then gone. Nothing else is lost, because the backup is only a few minutes old.

13. In the Terminal window, make a backup now:

    ```
    docker compose run --rm backup python /app/franca_backup.py backup
    ```

    The last line says `"result": "backed-up"` when it worked. If it says `backup-failed`, copy the output into the chat with Claude, and stop here.
14. Test the new backup in a scratch folder. Franca's data is not changed by this test.

    ```
    docker compose run --rm backup python /app/franca_backup.py restore-test
    ```

    This can take up to 15 minutes. The last line says `"result": "restore-test-passed"` when it worked. If it says `restore-test-failed`, copy the output into the chat with Claude, and stop here.
15. On your phone, open Franca and choose **Your passkeys**. In the box **Name for the passkey**, type `Rehearsal`. Tap **Add a passkey** and follow the steps on the phone. Check that **Rehearsal** is in the list of your passkeys. After the restore, this passkey should be gone.
16. In the Terminal window, stop the app:

    ```
    docker compose stop app
    ```

    The output ends with a line that says `Stopped`.
17. Wait for the alerts Franca/App, Franca/Sign-in page and Franca/Signed-in API on your phone. They come after about three minutes. If none has come after 10 minutes, write that down and go on.
18. Put back the backup from step 13:

    ```
    docker compose run --rm backup python /app/franca_backup.py restore-latest
    ```

    The last line says `"result": "restored"` when it worked. If it says `refused`, the app is still running: do step 16 again, then this step. If it says `restore-failed`, nothing was changed. Copy the output into the chat with Claude, and go on with the next step.
19. Start the app again:

    ```
    docker compose up -d app
    ```

    The output ends with a line that says `Started`. A few minutes later, a "resolved" message for each alert from step 17 arrives on your phone.
20. On your phone, open Franca. You are signed out, so sign in with Google. Choose **Your passkeys**. Check that **Rehearsal** is no longer in the list, and that your other passkeys are.
21. On the phone, delete the Franca passkey called Rehearsal from the phone's passwords. On an iPhone they are in **Settings**, then **Passwords**. On Android they are in **Google Password Manager**. The passkey no longer works, because Franca's data is from before you added it.
22. Close the Terminal window.

## Restart without a sign-in

23. Click the Start button, then the power button, then **Restart**. When the sign-in screen appears, do not sign in.
24. Wait five minutes.
25. On your phone, open Franca. Write down whether it opens.
26. On healthchecks.io, open the Franca check. Check that the time of the last ping is after the restart. If a "Franca is DOWN" message came, write that down.
27. Sign in to Windows.

## The report

28. In the folder from step 2, double-click `Get-FrancaReport.cmd`. If a message about allowing the app to make changes appears, click **Yes**. Nothing on the PC is changed by the report.
29. Wait until the report appears with the message "The report is copied". This takes up to a minute.
30. In the chat with Claude, paste the report with Ctrl+V. Below it, write what you saw at steps 5, 6, 7, 10, 17, 20, 25 and 26.

## If something goes wrong

- If Franca does not open at step 25, sign in to Windows and do steps 28 to 30. Write in the chat that Franca did not open. Do not change anything else.
- If the report stops with "The Franca system did not answer", open **Task Scheduler** on the PC and check that the task **Franca** is listed with the status **Running**. Copy the message into the chat.
- If you stop part of the way through, the steps can be done again from the start of a part.
