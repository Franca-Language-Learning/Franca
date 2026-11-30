# Logs on the PC

Each of Franca's containers has a log, which is kept by Docker in the Franca system on the PC. These logs are not sent anywhere.

## What the logs hold

The app's log has one line for each request, with the time and the tailnet address of the device that made it (an address that starts with 100.). The line also has the page or API path and the answer's status. The part of the address after `?` is left out. Google's one-time sign-in code is in that part, so it is not kept. Errors in the app are written to the same log.

The tailscale container's log has its start-up messages and errors, and lines about its connections to other devices in the tailnet. Such a line can have the internet address and port that a device connects from, which may be the address of a learner's home. By default, this log is uploaded to Tailscale's servers. That upload is switched off in Franca (`TS_NO_LOGS_NO_SUPPORT` in `infra/compose.yaml`), so Tailscale's support cannot look at this node's logs.

The logs of the other containers have their start-up messages and errors. In the status container's log there is a line for each check. There is no log of requests for Caddy, the web server.

## How long logs are kept

There is a size limit, and no time limit. At most 30 MB of log is kept for each container, in three files of 10 MB. When the third file is full, the oldest file is deleted. These limits are in `infra/compose.yaml`. The same limits are in Docker's own settings for other containers (`/etc/docker/daemon.json` in the Franca system), which are written by the installer.

For the app, that is about eight weeks of lines when nobody uses Franca, because there are about 6,000 lines a day from the health checks. There is a line for each request from a learner too, so with more use the log covers a shorter time.

A container's log is deleted with the container. After an update, the app's log is empty, so it covers the time since the update.

## Reading a log

1. Right-click the Start button and choose **Terminal (Admin)**. In that window, type these two commands, each followed by Enter, to open the Franca system and go to Franca's folder in it.

   ```
   wsl -d Franca -u root
   cd /opt/franca
   ```

2. Show the last 100 lines of the app's log:

   ```
   docker compose logs --tail 100 app
   ```

   For another container, type its name in place of `app`: `caddy`, `tailscale`, `updater`, `backup`, `status` or `socket-proxy`.
