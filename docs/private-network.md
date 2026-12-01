# Private network: steps in the Tailscale admin console

Franca is reached from phones and laptops over your tailnet, the private network between your devices in Tailscale. You do the steps under "Before the installer runs" and "After the installer has run" once, in the Tailscale admin console at https://login.tailscale.com/admin, signed in with the account you made for Franca. They take about twenty minutes. The other sections are for later: adding and removing learners, and what to do when a device is lost.

## Roles and access

A person needs access in Tailscale and an account in Franca:

- **Tailscale.** The device has to be in your tailnet, or belong to a person the machine `franca` is shared with, and its user has to be in `group:franca-learners`. Under the policy below, the people in that group can reach Franca's HTTPS port, and nothing else.
- **Franca.** The person has to sign in as the owner or as a learner the owner has invited. The first sign-in is with Google. After that, a person can add a passkey or recovery codes as other ways to sign in.

A person in `group:franca-learners` with no Franca account gets as far as the sign-in page. A person outside the group reaches nothing. Away from the PC, a Franca account cannot be used without a device that the policy allows.

### Roles in Tailscale

| Role | Who has it | What it can do |
|---|---|---|
| Owner | You, the product owner | Everything in the admin console. There is one Owner. |
| Admin (optional) | A trusted person who helps you look after the tailnet | Almost everything in the admin console, billing included. An Admin can change the policy and approve or remove devices and people, but cannot take the Owner role from you. Give this role to nobody unless you want help. |
| Member | A learner you invite into your tailnet, such as your partner | No access to the admin console. Their devices reach what the policy allows. |
| Shared user | A friend you share the machine `franca` with | Not a user of your tailnet. Their devices reach the machine `franca` and nothing else, and on it only what the policy allows. |
| Machine `franca` | The PC, through the installer | A tagged device. The tag `tag:franca` belongs to admins, so no learner can give a device that tag. No rule in the policy allows connections from it. |

The free Personal plan has the roles Owner, Admin and Member. The roles IT admin and Network admin are on paid plans only, and Franca does not need them. Do not give a learner the Admin role.

### Roles in Franca

| Role | Who has it | What it can do |
|---|---|---|
| owner | The Google account whose address you gave the installer as the owner's e-mail address. The first sign-in with that address makes the owner. There is one owner, and the owner cannot be disabled. | Invite learners, and disable or enable them. See the AI usage and change the spending limits. Work through Te controleren. Install course packs. The owner studies like any learner. |
| learner | A person the owner has invited by their Google address. An invitation is valid for 14 days. | Study, and see their own progress. A learner sees what another learner chooses to share with them, and nothing else of theirs. |

A disabled learner cannot sign in, and their data is kept. They can be enabled again. On the **Settings** page this is called switching their account off and on.

You invite learners on the **Settings** page, and you can withdraw an invitation there while it is open. You can also switch a learner's account off or on there. The link to the page is on the home page, and only you see it. The screens for AI usage, spending limits and Te controleren come with their own stories.

### What a learner should know before joining

Give a friend this part to read before they join, or tell them what it says. In it, "the owner" is you. It is about Franca as it is on 30 November 2026.

#### What is stored about a learner

These details about a learner are stored in Franca:

- The e-mail address of their Google account (their Google address), and the name on that account. That name is shown in Franca as their name. The invitation that the owner sent to the address is stored too.
- When and how they signed in. The web browser and the kind of device they used, such as a phone or a computer, are stored with each sign-in.
- Their passkeys and recovery codes, which are ways to sign in without Google. They are stored in a form that cannot be used to sign in as the learner.

There are no lessons yet. When lessons are built, their study history will be stored too, with the answers they give and the notes and goals they write. Franca will also get speaking practice and an AI partner to practise conversations with. When those are built, recordings of their voice and the text of their conversations with the AI partner will be stored as well.

#### Where it is kept and for how long

Everything is kept in Franca's database on the owner's PC. There are copies of the database in these places:

- The backups, on a second disk in the PC (disk J:). They are encrypted with a password the owner has. A backup is kept for up to a year.
- Copies made on the PC before Franca is updated. The last five of them are kept.
- A copy made on the PC when the owner restores the database from a backup. It is kept until the owner deletes it.

There is no automatic deletion in Franca yet, so everything is kept. The plan is to delete recordings and conversations with the AI partner after 30 days, and records of sign-ins after a year at most.

Franca also has a log on the PC. A line is added to it each time one of the learner's devices opens a page or asks Franca for something else. The line has the time and the part of Franca that was asked for. It also has the device's address in Tailscale's private network (see "Who can see it"), which is different from its address on the internet. A line is kept for about eight weeks at most, and for less time when Franca is used a lot or has been updated. When there is an error in Franca, the line for that request can also have details from it, such as the learner's e-mail address.

#### Who can see it

- The owner can open Franca's database and the log on the PC and read anything in them, such as the learner's Google address and when and how they signed in. There is nothing in Franca to prevent that. A person who signs in to the PC with the owner's Windows account can read the same.
- Other learners cannot see any of it. Later, a learner will be able to choose to share some of their progress with another learner.
- When the AI partner is built, the owner will see in Franca how much a learner has used it and what it has cost. What was said is not shown there, but it is in the database.
- When the screen for checking exercises is built, a learner will be able to report a problem with an exercise. The owner will see the report on that screen, with the answer that the report is about.
- Google knows when the learner signs in with Google, and that the app is called Franca. A sign-in with a passkey or a recovery code does not go through Google.
- Tailscale is the company that makes the app the learner uses to connect their devices to the PC. Tailscale has a list of the learner's devices and knows when they are online. There is also a log from Tailscale's program on the owner's PC. It can have the internet address that a device connects from, such as the address of the learner's home. This log is kept on the PC. Normally it would also be sent to Tailscale, but that is switched off for Franca.
- The owner adds a learner in Tailscale in one of two ways, which are described after this note. If the owner shares the PC with the learner, the owner sees in Tailscale the e-mail address the learner used to accept the share. If the learner is a member of the owner's private network, the owner sees the names of their devices and when they were last online.
- Nothing is sent to an AI company yet, because the AI partner is not built. When it is built, what the learner says or writes to the AI partner will be sent to the AI company (Anthropic or Mistral). The company keeps it for as long as its own terms of use say.

#### Asking for a copy or for deletion

A learner who wants a copy of their data, or wants it deleted, asks the owner. There is no way to do either in Franca yet, but both are planned. Until then, their data is kept, even after the owner takes away their access. After their data is deleted, a copy of it can stay in the backups for up to a year. It can also stay in the copies on the PC that were made before an update or before a backup was restored, until those copies are replaced or deleted.

For you as the owner, there is more about the logs in `docs/logs.md`, and about who else could reach the data in "Other ways into Franca and the PC" below.

### Friends: sharing the machine or inviting into the tailnet

A friend can have the machine shared with them or be invited as a Member:

| | Share the machine `franca` | Invite as a Member |
|---|---|---|
| What the friend can reach | The machine `franca`, and on it only port 443, because of the policy. The machine cannot open connections to the friend's devices. | Whatever the policy allows. With the policy below, that is port 443 on `franca`. |
| Cost | Shared users do not count as users. | Each Member counts. On the free Personal plan there can be six users, you included. Beyond six, a paid plan is needed. The cheapest is Standard, at $8 for each user a month. |
| Your work | Share by e-mail, and add the friend's login to the group. To remove: revoke the share and take the login out of the group. | Invite the person and approve them. Approve each of their devices, and add the address to the group. To remove: delete the user and take the address out of the group. |
| What the friend needs | Their own Tailscale account, in which they are the Owner. A new free account is enough. If they have changed the policy of their own tailnet, it has to allow connections to `franca`. | A Tailscale account that they use for your tailnet. If they use Tailscale for other things, they switch between accounts in the app. |

Share the machine with friends. With a share, a friend has the least access. A shared user reaches one machine, and your other devices and your tailnet's settings are not visible to them. It costs nothing, and it is fewer steps for you, both to add and to remove. The price is that you do not approve a friend's devices yourself: any device the friend signs in to their own tailnet can reach Franca's sign-in page. Franca's own sign-in is still needed after that.

Invite your partner as a Member. Their devices are then approved by you, like your own.

## Before the installer runs

1. Open the **DNS** page. Check that **MagicDNS** is on. If it is off, click **Enable MagicDNS**.
2. On the same page, under **HTTPS Certificates**, click **Enable HTTPS** and confirm. Franca needs this to get a certificate for its Tailscale name.
3. Note the tailnet name at the top of the DNS page. It ends in `.ts.net`, for example `tail1234.ts.net`. Franca's address will be `https://franca.` followed by that name.
4. Open **Settings**, then **Device management**, and switch on the setting for device approval. From now on, a new device can reach nothing in your tailnet until you approve it. Without this, anyone who signs in with a Member's Tailscale account could add a device.
5. Open **Settings**, then **User management**. Check that **User Approval** is on, and switch it on if it is not. A person who joins your tailnet, also by an invitation you sent, then waits for your approval. Tailnets made since 22 May 2025 have it on already.
6. Open the **Access controls** page and choose the JSON editor. Replace all of the text with the policy below.

   ```json
   {
     // Franca (docs/private-network.md in the Franca repository).
     "groups": {
       // The Tailscale login addresses of the people who may open Franca: you, Members and friends.
       "group:franca-learners": ["owner@example.com", "partner@example.com", "friend@example.com"]
     },
     "tagOwners": {
       "tag:franca": ["autogroup:admin"]
     },
     "grants": [
       // The people in the group can reach Franca's HTTPS port, and nothing else on the PC.
       {"src": ["group:franca-learners"], "dst": ["tag:franca"], "ip": ["tcp:443"]}
     ],
     // There is no "ssh" section, so Tailscale SSH is off in the tailnet.
     // There is no "nodeAttrs" section, so Funnel cannot be switched on.
     // There is no "autoApprovers" section, so no exit node or subnet route is approved without you.
     "tests": [
       // These tests are run at each save, and a change that breaks one is refused.
       {
         "src": "group:franca-learners",
         "proto": "tcp",
         "accept": ["tag:franca:443"],
         "deny": ["tag:franca:22", "tag:franca:80", "tag:franca:8080", "tag:franca:8081"]
       },
       {"src": "not-a-learner@example.com", "deny": ["tag:franca:443"]}
     ]
   }
   ```

7. In the line with `group:franca-learners`, replace the example addresses with the addresses that you, your partner and any friends sign in to Tailscale with. Remove the examples you do not need, and keep the quotes and commas as they are. Leave `not-a-learner@example.com` in the tests as it is. Click **Save**. A typing mistake in an address is not reported. The save works, but that person cannot open Franca. If the console says that a test failed, the policy differs from the one above, so paste it again.

   There is no rule that starts from `tag:franca`, so Franca cannot open a connection to any of your devices. There is no rule between a person's own devices either. If you want your own devices to reach each other over Tailscale, for example for remote desktop from your laptop to another computer, add this line under `"grants": [`, followed by a comma:

   ```
   {"src": ["autogroup:member"], "dst": ["autogroup:self"], "ip": ["*"]}
   ```

   Without that line, a stolen phone in the tailnet cannot be used to reach your other devices. Sending files with Taildrop between your own devices works with or without it.
8. Open **Settings**, then **Keys**, and click **Generate auth key**.
9. Leave **Reusable** and **Ephemeral** off. Choose an expiry of one day. That is enough, because the key is used once, when the installer runs.
10. Switch **Pre-approved** on. Without it, the machine `franca` waits for your approval after the installer has run.
11. Switch **Tags** on and choose `tag:franca`.
12. Click **Generate key** and copy the key. It starts with `tskey-auth-`. Keep it in your password manager until the installer asks for it. Do not send it by e-mail or chat.

## After the installer has run

13. Open the **Machines** page. There is now a machine called `franca` with the tag `tag:franca`. A tagged machine has no key expiry, so it stays in the tailnet without a new key. If it shows **Needs approval**, click the **…** button beside it and choose **Approve**.
14. On your phone, with the Tailscale app connected, open `https://franca.` followed by your tailnet name. You should see Franca's start page, with a padlock in the address bar.
15. In the admin console, open **Settings**, then **User management**. Under **Admin Console Session Timeout**, choose an inactivity period of one day, or the value closest to it. A browser that is left signed in to the admin console is then signed out after a day without use.
16. From now on, sign out of the admin console when you have finished, and do not stay signed in to it on your phone. A session that is open on a device that is lost cannot be ended from another device.

## Adding a learner

For your partner, or anyone you invite as a Member:

17. Open the **Users** page, click **Invite external users**, type the person's address, choose the role **Member** and click **Invite**.
18. When the person has accepted, they are listed on the **Users** page, marked **Needs approval**. Click the **…** button beside them and choose **Approve**.
19. Each device they add is listed on the **Machines** page, marked **Needs approval**. Approve it in the same way, once you know it is theirs.
20. On the **Access controls** page, add their Tailscale login to `group:franca-learners` and click **Save**. Their Tailscale login is the address they use to sign in to Tailscale.
21. In Franca, open **Settings** on the home page. Under **Invite someone**, type the address of their Google account and click **Invite**. If you are asked to sign in again, sign in, open **Settings** again and repeat this step. No e-mail is sent, so tell the person that they can sign in. They need to sign in within 14 days. If they do not, invite them again.

For a friend:

22. Ask the friend to install Tailscale and sign in. If they have no Tailscale account, a free one is made when they sign in, with them as its Owner.
23. On the **Machines** page, click the **…** button beside `franca` and choose **Share**. On the **Share by email** tab, type the friend's address and click **Share**. Do not use a reusable invite link, because anyone who gets the link could accept it.
24. The friend opens the e-mail from Tailscale and accepts the share.
25. On the **Machines** page, click the **…** button beside `franca` again, choose **Share** and note the login shown for the friend. It can differ from the address you typed, for example a GitHub login that ends in `@github`. On the **Access controls** page, add that login to `group:franca-learners` and click **Save**.
26. In Franca, invite them by the address of their Google account, as in step 21. It can differ from their Tailscale login.
27. The friend opens `https://franca.` followed by your tailnet name, and signs in with Google.

## Removing a learner

28. For a friend: on the **Machines** page, click the **…** button beside `franca` and choose **Share**. Find the friend, open the menu beside them and choose **Revoke invite**.
29. For a Member: on the **Users** page, click the **…** button beside them and choose **Delete user**. Their devices are removed from your tailnet with them.
30. On the **Access controls** page, take their Tailscale login out of `group:franca-learners` and click **Save**.
31. In Franca, open **Settings** on the home page. Click **Switch off…** under the learner's name, then click the button with their name in it, such as **Switch off Sam’s account**, to confirm. If you are asked to sign in again, sign in, open **Settings** again and repeat this step. The learner is signed out on all their devices. Their data is kept, and they cannot sign in.

## A lost or stolen device

32. If the device is in your tailnet, open the **Machines** page, click the **…** button beside it and choose **Remove**. If it is a friend's device, the friend removes it in their own admin console, or you revoke their share with step 28.
33. On another device, open Franca and choose **Your devices** on the home page. Click **Sign out** beside the lost device.
34. If the lost device had a passkey for Franca, choose **Your passkeys** on the home page and remove that passkey.
35. If the lost device was signed in to your Google account, open https://myaccount.google.com/device-activity on another device, choose the lost device and click **Sign out**. If more than one entry has the lost device's name, sign out of each. Then change your Google password. A learner does the same for their own Google account.
36. If the lost device was signed in to the Tailscale admin console, that session stays open until a day has passed without use (step 15). On the next two days, check the **Access controls** and **Machines** pages for changes you did not make.

## A helper Admin

37. To give someone the Admin role, invite them as in steps 17 to 19. Then, on the **Users** page, click the **…** button beside them and change their role to **Admin**.
38. To take the role away, change their role back to **Member** in the same menu, or choose **Delete user**. Do this as soon as they stop helping.

## Account security

- Switch on 2-Step Verification on your Google account, and ask each learner to do the same on theirs. With your Google account, a person can open the Tailscale admin console as Owner and Franca as owner, so anyone with your password could change the policy and read the data. With a learner's Google account, a person can open Franca as that learner.
- Leave key expiry on for your devices and the learners' devices, as it is by default. A device then has to sign in to Tailscale again every 180 days, so a device that is lost and not noticed drops out of the tailnet. The machine `franca` has no key expiry, because there is nobody at the PC to sign it in again. No rule in the policy allows connections from it, and you can remove it on the **Machines** page.

## Settings that stay off

- **Tailscale SSH.** The policy has no `ssh` section, so Tailscale SSH is off in the tailnet. Franca does not need it.
- **Funnel.** With Funnel, a device would be open to the public internet. Funnel needs a `funnel` attribute under `nodeAttrs` in the policy, and the policy has none. If a message asks you to add it, do not.
- **Exit node and subnet routes.** Do not approve `franca`, or any other device, as an exit node or for subnet routes. If the **Machines** page shows a request for either, leave it unapproved. The policy has no `autoApprovers` section, so nothing is approved without you.
- **Sharing with anyone else.** Share the machine `franca` with friends only, as in steps 22 to 27. A shared user reaches only the machine that was shared and only what the policy allows them, which is port 443 when their address is in the group, and nothing when it is not.
- **Tailnet Lock.** Leave it off for now. With Tailnet Lock, no device can join the tailnet until it has been signed from one of your trusted devices. That is a protection even if Tailscale's own servers were broken into. It cannot be on together with device approval, so you would give up step 4. Each new device, and each friend's device that uses the share, has to be signed from a trusted device, and an Android phone cannot sign. You would also have to keep the secrets for switching it off, or lose the tailnet if anything goes wrong. A stolen phone or a stolen password is far more likely than an attack on Tailscale's servers, and device approval with 2-Step Verification is a defence against those, with less work. Think about it again if Franca later keeps data that is more sensitive.

## Other ways into Franca and the PC

- **On the PC itself.** Franca's web server is on http://localhost:8080 and the status dashboard on http://localhost:8081. Both are open on the PC only, not on your home network. The installer does not change how WSL is connected and adds no port forwarding or firewall rules. The two ports are open on the loopback address inside the Franca system, so they stay on the PC whichever networking mode WSL uses. Franca's start page opens on port 8080. Signing in there with Google or a passkey does not work after the installation, because both are tied to the Tailscale address. A recovery code may work there, so keep recovery codes as safe as a password. The dashboard has no sign-in, so anyone at the PC can see it. It lists the checks and their results, and no learner data.
- **Over the tailnet.** Only port 443 on `franca` is open to the people in the group. The tailscale container's health check and the socket proxy that the updater uses to reach Docker are on Franca's internal networks, which the tailnet and the PC's network cannot reach.
- **Your Windows account.** Anyone who can sign in to Windows on the PC with your account, or with another administrator account, can open the Franca system and read all of Franca's data and secrets. Keep a password or PIN on those accounts and lock the screen when you leave the PC.
- **The backup disk.** The backups on disk J: are encrypted with the backup password. Anyone who has both the disk and the password can read all learners' data, so keep the password in your password manager and nowhere else.
- **The alert topic and the ping address.** Anyone who knows the ntfy topic can read your alerts and send you false ones. Anyone with the healthchecks.io ping address can send heartbeats, which would hide that the PC is off, or send a false alert. Keep both in your password manager, and do not send them by e-mail or chat.
- **The auth key.** The key is used once by the installer, and its copy on the PC is then emptied. The key expires after one day.

## Reaching Franca and joining again

- Franca cannot be reached from the internet. To open Franca, a device has to be in your tailnet, or have the machine shared with it, and signed in with an address in `group:franca-learners`.
- The alerts to ntfy.sh and the heartbeats to healthchecks.io (hc-ping.com) go over the PC's internet connection. The tailnet policy does not apply to them.
- Tailscale gets Franca's certificate from Let's Encrypt. If HTTPS certificates are switched off on the DNS page, Franca cannot be opened over HTTPS, and no certificate is taken from anywhere else. Switch them on again with step 2.
- The name `franca.` plus your tailnet name is published in the public logs of HTTPS certificates. Anyone can see that a device of that name exists. Knowing the name is not enough to get in.
- If the PC has to join again, for example after a reinstall, make a new key with steps 8 to 12, run the installer again and paste the key when it asks.
- To run the installer again on a PC that is still in the tailnet, for example to change an answer, press Enter at the question about the auth key. The saved Tailscale state is used. If the installer says "Franca could not sign in to your tailnet with the saved Tailscale state", make a new auth key with steps 8 to 12 and run the installer again with that key.
