# Installer

The installer for the owner's Windows PC (stories E01-011 and E01-012). The owner's steps are in `docs/installing-franca.md`. Each release has the installer as `franca-installer.zip`, made by the release workflow from these files, the updater (`infra/updater/franca_updater.py`), `infra/compose.yaml`, `docs/installing-franca.md` and `docs/m0-rehearsal.md`.

| File | What it is |
|---|---|
| `windows/Install-Franca.cmd` | Starts the Windows part with administrator rights |
| `windows/Install-Franca.ps1` | The Windows part: WSL, the Franca system, the questions, the scheduled task and the power settings |
| `windows/PSScriptAnalyzerSettings.psd1` | The settings for PSScriptAnalyzer, which checks the Windows part in the pipeline |
| `windows/tests/Install-Franca.Tests.ps1` | Pester tests of the Windows part's functions that do not need Windows |
| `windows/Get-FrancaReport.cmd` | Starts the report for the M0 rehearsal with administrator rights (story E01-019) |
| `windows/Get-FrancaReport.ps1` | The report for the M0 rehearsal (`docs/m0-rehearsal.md`). It reads the state of Franca and changes nothing |
| `windows/tests/Get-FrancaReport.Tests.ps1` | Pester tests of the report's functions that do not need Windows |
| `linux/franca_install.py` | The Linux part, which runs as root in the Franca system with Debian's Python 3.13 |
| `linux/tests/test_install.py` | Tests of the Linux part. They run with the server's tests |

## How Franca runs on the PC

- Franca runs in a WSL 2 system called Franca, with Debian and systemd. Docker Engine runs there as a service, so Docker Desktop is not needed.
- The bundle is in `/opt/franca` inside that system: `compose.yaml`, `.env` and the `secrets` folder. The data is in Docker volumes inside the system, not on the Windows disk.
- The backups go to `/mnt/j/franca-backups`, which is a folder on disk J:. `/etc/wsl.conf` mounts Windows disks with the `metadata` option, so that the folder can belong to the backup container's user (10001).
- A scheduled task called Franca runs `wsl.exe -d Franca -u root -e sleep infinity` when the PC starts, as the owner, with S4U, so no password is stored. The task keeps the Franca system running. systemd starts Docker in it, and Docker starts the containers.
- Sleep and hibernation on mains power are switched off.
- Debian's security updates and Docker's updates are installed in the Franca system each night at 05:00 UTC (story E01-018). This is described in the next section.

## The Linux part

The answers are given as JSON on standard input, so that no secret appears in a command line. The steps are in the module's docstring. The Linux part can be run more than once. Generated secrets are kept, and the backup password and the topic are shown only in the run that makes them.

Before the first release exists, or in the rehearsal, `--release-file` names local images, and `--skip-docker` and `--ntfy-url` leave out the steps that need the internet. `infra/tests/rehearse_install.py` runs the Linux part this way in the pipeline, with Headscale in place of Tailscale. With `--skip-docker`, Docker's own settings file (`/etc/docker/daemon.json`) is not changed either.

Without `--skip-docker`, Franca's settings are added to `/etc/docker/daemon.json`, and the other settings in it are kept. Before the first change, the file is copied to `/etc/docker/daemon.json.before-franca`. Docker is restarted when the file changed. If Docker does not start with the new file, the old file is put back and the installer stops with a message.

## Security updates of the Franca system

Without `--skip-docker`, the installer also installs unattended-upgrades, Debian's tool for installing updates without a person (story E01-018). These parts are added to the Franca system:

| File | What it is |
|---|---|
| `/etc/apt/apt.conf.d/52franca-unattended-upgrades` | The package sources that unattended-upgrades takes updates from: Debian's security updates and point releases, and Docker's package source. apt's own update timers are switched off here |
| `/etc/systemd/system/franca-system-updates.timer` and `.service` | At 05:00 UTC each night: a wait while a backup or an update is running, then `apt-get update` and `unattended-upgrade`. Docker is restarted by its packages when Docker Engine or containerd is upgraded, and it is started again if it is not running after that |
| `/etc/systemd/system/franca-system-updates-report.timer` and `.service` | Each hour: a report of the state to health monitoring |
| `/var/lib/franca/system-updates.json` | The result of the last night |

The timers run `/opt/franca-installer/franca_install.py --system-updates run` and `--system-updates report`, so running the installer again updates them too. The report goes to the status container's port on the loopback address (`FRANCA_STATUS_PORT`, 8081 by default), with the push token from the bundle's `secrets` folder. On the dashboard it is the line **System updates** in the group **Nightly**, and when the updates fail, or no night has succeeded for 50 hours, or no report has arrived for two hours, the alert *Nightly/System updates* is sent to the owner's phone.

05:00 UTC is after the nightly update at 02:30 and the backup at 03:30. If restic, cosign or Docker Compose is still running in the Franca system then, there is a wait of up to 30 minutes, and after that the updates are put off to the next night. Docker has live restore switched on, so the containers keep running while it is restarted. `docs/package-updates.md` has the list of what is updated on the PC, and when. `infra/tests/rehearse_system_updates.py` checks the settings against Debian's and Docker's package sources in a Debian 13 container in the pipeline.

## Known limits

- The Windows part cannot be tested in the pipeline, because GitHub's Windows machines cannot run WSL 2. Its functions that do not need Windows have Pester tests, and the rest is tried on the owner's PC at the M0 rehearsal (`docs/m0-rehearsal.md`, with the records in `docs/rehearsals/`).
- `wsl.exe --install` with `--name` and `--location` needs a recent WSL. The installer runs `wsl.exe --update` first.
- A scheduled task with S4U is the way to start WSL before anyone signs in without storing a password. If it does not start WSL on the owner's PC, the task can be changed to store the owner's password, which the owner types in Task Scheduler.
- The backup disk has to be NTFS. On exFAT or FAT32, Linux owners are not kept, and the installer stops with a message.
- The owner is asked six questions. The acceptance criteria of story E01-011 name three. Two of the extra questions are the Google client ID and the backup disk letter. The question about the healthchecks.io ping address was added with story E01-012. When the backup disk has Franca backups already, there are two more: the existing backup password, and whether to put back the latest backup.
- The updater changes image references in `.env` and not `compose.yaml`. A release that changes `compose.yaml` needs the installer to be run again. The socket proxy's image is named in `compose.yaml`, so a new socket proxy is installed in the same way.
- On a PC that was installed before story E01-018, the updater that is running and its `compose.yaml` are older, so the backup, the socket proxy and the updater are not replaced after an update. The new images are written to `.env`, and they are started when the installer is run once more.
