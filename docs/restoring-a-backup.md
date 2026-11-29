# Restoring a backup

Franca is backed up nightly to the backup folder on disk J:. The backups are encrypted with the backup password, which the installer showed you once and asked you to keep in your password manager. Without that password the backups cannot be read.

Once a month a backup is restored as a test in a scratch folder. The copy is checked, and Franca is started on it. When a backup or a test fails, or does not run, an alert is sent to your phone (see `docs/health-alerts.md`).

## Putting back the latest backup

Do this only if Franca's data is lost or damaged. Everything learned since the last backup (at most a day) is lost. The current database is kept beside the restored one, as `franca-before-restore-<date and time>.db`, in case it is needed. This works when the current database is damaged too.

1. Right-click the Start button and choose **Terminal (Admin)**. In that window, type these two commands, each followed by Enter, to open the Franca system and go to Franca's folder in it.

   ```
   wsl -d Franca -u root
   cd /opt/franca
   ```

2. Stop the app:

   ```
   docker compose stop app
   ```

   The output ends with a line that says `Stopped`. After about three minutes, you get the alerts Franca/App, Franca/Sign-in page and Franca/Signed-in API on your phone. They are expected while the app is stopped, and "resolved" messages follow after step 4.

3. Put back the latest backup:

   ```
   docker compose run --rm backup python /app/franca_backup.py restore-latest
   ```

   The last line of the output says `"result": "restored"` when it worked. If it says `refused`, the app is still running. Do step 2 again. If it says `restore-failed`, the reason is after `"message"`. Nothing was changed. Copy the output and ask Claude for help.
4. Start the app again:

   ```
   docker compose up -d app
   ```

   The output ends with a line that says `Started`.

5. Open Franca at the address you normally use. Everyone is signed out by the restore, so sign in again, and check that your progress is there. If it isn't, ask Claude for help. Your old data is still in the `franca-before-restore` file.
6. Do the steps in the next section.

## What a restore undoes

After a restore, Franca's data is as it was when the backup was made, up to a day earlier. All sign-ins are ended by the restore, so everyone has to sign in again. A device that was signed out after the backup was made stays signed out.

Other changes made after the backup are lost, and have to be made again. Tell the learners about these steps too, because they apply to their own passkeys and codes.

7. If you removed a passkey after the backup was made, for example the passkey of a lost phone, it works again. On the home page, choose **Your passkeys**, click **Remove…** beside it, and confirm.
8. If you added a passkey after the backup was made, it is not in the restored data, so it does not work. On the device, delete the Franca passkey in its password manager. Then add the passkey again under **Your passkeys**.
9. If you made new recovery codes after the backup was made, they no longer work, and the codes from before work again. On the home page, choose **Your recovery codes**, click **Make new recovery codes**, then **Make new codes**, and save the new codes.

## Restoring onto a new PC

Use these steps when Franca has to be installed again with the backups on disk J:. This is the case when the PC or its disk C: has been replaced, or when the Franca system was removed from WSL. Some things that Franca needs are not in the backups, so have these at hand in your password manager:

- the backup password
- the client ID and the client secret of your Google sign-in client (if the secret is no longer shown in the Google Cloud console, click **Add secret** there and copy the new one)
- the healthchecks.io ping address, if you made a check on healthchecks.io

The steps:

10. Connect disk J: to the PC. In File Explorer, check that the disk has the folder `franca-backups`.
11. On a computer, open https://login.tailscale.com/admin/machines and sign in. Click the **…** button beside the old machine called `franca`, choose **Remove** and confirm. If you skip this step, the new PC is called `franca-1`. Franca then has a new address, and passkeys do not work with it.
12. Make a new Tailscale auth key with steps 8 to 12 of `docs/private-network.md`.
13. On the PC, do steps 5 to 9 of `docs/installing-franca.md` to start the installer and answer its questions. At the question about the Tailscale auth key, paste the new key. At the question about the healthchecks.io ping address, paste the address from your password manager.
14. After the question about the healthchecks.io ping address, the installer says "Disk J: has Franca backups on it already." and asks for the backup password. Paste the backup password from your password manager with a right-click, and press Enter. It is not shown as you type. If the installer does not say this and goes on to "Installing Docker and starting Franca", it did not find the backups. Close the installer window, check step 10 and the letter of the disk, and start again at step 13.
15. At the question "Put back the latest backup now?", type `yes` and press Enter.
16. Wait while Docker is installed and Franca is started. This takes 10 to 20 minutes. If the installer stops with "The backup password does not open the backups", the password is not the right one. Check it in your password manager and do step 13 again. Franca was not started, and the backups were not changed. If the PC restarts before the installer has finished, or the installer stops with another message and you have fixed the problem it describes, do step 13 again with the same answers, and type `yes` again at step 15.
17. When the installer has finished, it says "The latest backup was put back". The backup password is not shown, because it is the one you typed. A new alert topic is shown. Save it in your password manager in place of the old one.
18. In the ntfy app on your phone, open the old topic, tap the menu at the top right and choose **Unsubscribe**. Then tap **+**, type the new topic exactly as shown, and tap **Subscribe**. Check that the installer's test alert arrives.
19. If you made a check on healthchecks.io, connect it to the new topic. Do steps 22 to 28 of `docs/health-alerts.md` with the new topic. Then, on the **Integrations** page of healthchecks.io, click the bin icon at the end of the row of the old ntfy integration and confirm.
20. If the address that the installer showed is not the one you used before (for example it has `franca-1` in it), the old machine was still in the tailnet. Remove the old machine as in step 11. Then do step 13 of `docs/installing-franca.md` with the new address, and tell the learners the new address. Passkeys made for the old address do not work with the new one, so everyone signs in with Google and adds their passkey again under **Your passkeys**.
21. If you had shared the machine with friends, the share was removed with the old machine. Share the new `franca` machine with them again, with steps 23 to 25 of `docs/private-network.md`.
22. On your phone, open Franca, sign in with Google and check that your progress is there.
23. Do steps 7 to 9 above, for the changes made after the backup.
24. Do step 16 of `docs/installing-franca.md` to check that Franca starts after a restart of the PC.

## Restoring an older backup

These backups are kept:

- one a day for 14 days
- one a week for 8 weeks
- one a month for 12 months

The steps for restoring an older backup are not written up yet. Ask Claude for help, and have the backup password ready.
