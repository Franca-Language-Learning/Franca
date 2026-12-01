# The M0 rehearsal on your PC

Before milestone M0 is finished, you have to try an update and the restore of a backup on the PC that runs Franca. Franca also has to start again after a restart when nobody signs in to Windows (story E01-019). These steps are for that rehearsal, and they take about an hour and a half. At the end you paste a short report into the chat with Claude, and Claude keeps the record in `docs/rehearsals/`.

## What the rehearsal changes

In the restore part, you make a backup and then make one change to your passkeys in Franca. Then you put the backup back, and that change is undone. Everyone is signed out by the restore, so you and the other learners sign in again afterwards. Nothing else is lost.

## Before you start

1. Franca has to be installed on the PC already, with the steps in `docs/installing-franca.md`. On your phone, open Franca and check that you can sign in.
2. On the PC, open https://github.com/Franca-Language-Learning/Franca/releases in a browser. Under the latest release, click `franca-installer.zip` to download it.
3. Right-click `franca-installer.zip`, choose **Extract All** and click **Extract**. Keep the folder that opens, because you need the file `Get-FrancaReport.cmd` in it at the end. If the folder does not have that file, the latest release is older than these steps. Ask Claude in the chat for a new release, and do steps 2 and 3 again when it is listed on the releases page.
4. Tell the other learners not to use Franca for the next hour and a half. During the restore, everyone is signed out, and anything they do in that time is lost.
5. Do the rehearsal in the daytime, because the nightly update and backup are between 3 and 6 in the morning.

## Heartbeat and alerts

The heartbeat is a short signal that is sent from the PC to healthchecks.io every five minutes. When the heartbeats stop, you get a message on your phone through ntfy. How this was set up is in `docs/health-alerts.md`.

6. On a computer, open https://healthchecks.io and sign in. Click the Franca check. Its status should be **up**, and the time of the last heartbeat should be a few minutes ago.
7. At the top of the page, click **Integrations**. Click **Test!** beside the ntfy integration. Check that the test message arrives in the ntfy app on your phone.
8. On the PC, open http://127.0.0.1:8081 in a browser. This is the dashboard of Franca's health checks. Check that the checks are green, and write down the name of any check that is red.

## Update

9. Right-click the Start button and choose **Terminal (Admin)**. If a message about allowing the app to make changes appears, click **Yes**. In the Terminal window, type these two commands, and press Enter after each one:

   ```
   wsl -d Franca -u root
   cd /opt/franca
   ```

10. To start the update now instead of waiting for the night, type this command and press Enter:

    ```
    docker compose exec updater python /app/franca_updater.py --once
    ```

    This can take up to 10 minutes. Leave the window open until the update has finished. At the end, there is a line that starts with `{"result":`. When the release has a new updater, the command can stop a few minutes after that line, with no further message, because the updater's container is replaced. That is expected.
11. Look at the word after `"result":` in that line:
    - `installed`: the newest release is installed. Go to step 13.
    - `up-to-date`: Franca has the newest release already. It may have been installed by the nightly update. Go to step 12.
    - `rolled-back`: the new release did not start, and the release that was running before was put back with its data. This is called a rollback. Copy the output into the chat with Claude, and go to step 13.
    - `rollback-failed`: the new release did not start, and putting back the old release failed too. Franca may not be running. Copy the output into the chat with Claude, and stop here.
    - `partly-updated`: the new release is installed, but a new image of the backup, the socket proxy or the updater did not start, and the old one was started again. Copy the output into the chat with Claude, and go to step 13.
    - any other word: nothing was changed, and the release that Franca had is still running. Copy the output into the chat with Claude, and go to step 14.
12. In the chat, ask Claude for a release for the rehearsal. When the new release is listed on the releases page, do steps 10 and 11 again.
13. On your phone, open Franca. Check that it opens and that you are still signed in.

## Rollback

There is nothing for you to do in this part. There is no safe way to make an update fail on purpose on your PC. Only releases signed by Franca's automatic release process on GitHub are installed, so a failing update would need a broken release on the releases page. Instead, the rollback is rehearsed in the automatic checks on GitHub (the pipeline), with Franca running in Docker as it does on your PC. Claude adds that result to the record.

On your PC, the report at the end lists the copy of the database that was taken before the update in step 10. In a rollback, that copy is put back.

## Restore

In this part you make a backup, and a few minutes later you put it back. If you have to stop before the end of this part, first read "If you stop part of the way" at the end of these steps.

14. In the Terminal window, type this command and press Enter to make a backup now:

    ```
    docker compose run --rm backup python /app/franca_backup.py backup
    ```

    When it has worked, there is a line with `"result": "backed-up"`. If it says `backup-failed`, copy the output into the chat with Claude, and go to step 24.
15. To test the new backup, type this command and press Enter. The test is done on a copy in a separate folder, and Franca's data is not changed.

    ```
    docker compose run --rm backup python /app/franca_backup.py restore-test
    ```

    This can take up to 15 minutes. When it has worked, there is a line with `"result": "restore-test-passed"`. If it says `restore-test-failed`, copy the output into the chat with Claude, and go to step 24.
16. On your phone, open Franca and choose **Your passkeys**. What you do next depends on the list.
    - If the page says "You have no passkeys yet", type `Rehearsal` in the box **Name for the passkey**. Tap **Add a passkey** and follow the steps on the phone. Check that **Rehearsal** is now in the list. After the restore, it should be gone.
    - If there are passkeys in the list, write down the name of the first one. Tap **Remove…** beside it, then tap the button that says **Remove** and the name of the passkey. Check that it is no longer in the list. After the restore, it should be back. If you are signed out after this, sign in again with Google.
17. If Franca says that you signed in more than 15 minutes ago, tap **Sign in again** and sign in with Google. Then choose **Your passkeys** and do step 16 again.
18. In the Terminal window, type this command and press Enter to stop the app:

    ```
    docker compose stop app
    ```

    The output ends with a line that says `Stopped`. Franca cannot be used until step 21.
19. Wait for two alerts on your phone, named Franca/App and Franca/Signed-in API. They arrive after about three minutes. If neither has arrived after 10 minutes, write that down and go on with the next step.
20. To put back the backup from step 14, type this command and press Enter:

    ```
    docker compose run --rm backup python /app/franca_backup.py restore-latest
    ```

    Leave the window open until the restore has finished. When it has worked, there is a line with `"result": "restored"`. If it says `refused`, the app is still running. Do step 18 again, then this step. If it says `restore-failed`, nothing was changed. Copy the output into the chat with Claude, and go on with the next step.
21. To start the app again, type this command and press Enter:

    ```
    docker compose up -d app
    ```

    The output ends with a line that says `Started`. A few minutes later, there is a "resolved" message on your phone for each alert from step 19.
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
28. On your phone or another computer, open the Franca check on healthchecks.io. Check that the time of the last heartbeat is after the restart. If a "Franca is DOWN" message came on your phone, write that down.
29. Sign in to Windows.

## The report

30. In the folder from step 3, double-click `Get-FrancaReport.cmd`. If a message about allowing the app to make changes appears, click **Yes**. Nothing on the PC is changed by the report.
31. Wait until the report appears with the message "The report is copied". This takes up to a minute.
32. In the chat with Claude, paste the report with Ctrl+V. Below it, write what you saw at steps 6, 7, 8, 11, 13, 16, 19, 21, 22, 27 and 28.

## If something goes wrong

- If Franca does not open at step 27, sign in to Windows and do steps 30 to 32. Write in the chat that Franca did not open. Do not change anything else.
- If the report stops with "The Franca system did not answer", open **Task Scheduler** on the PC. To open it, click the Start button, type `Task Scheduler` and press Enter. Check that the task **Franca** is listed with the status **Running**. Copy the message into the chat.

## If you stop part of the way

- While step 10, 14, 15 or 20 is running, do not close the Terminal window. If the window is closed before the command has finished, Franca can be left stopped. If that happens, ask Claude for help.
- If you stop between step 16 and step 18, the change to your passkeys stays. A **Rehearsal** passkey works, and you can keep it or remove it under **Your passkeys**. If you removed a passkey, sign in with Google and add it again under **Your passkeys**.
- If you stop between step 18 and step 21, do step 21 before you stop. Until you do, Franca is stopped, and it does not start again when the PC restarts.
- If you stop between step 21 and step 23, do steps 22 and 23 when you can.
- At any other point, nothing has to be put right. To do a part again later, start at its first step.
