# Package updates

## The seven-day rule

A package release is not installed until it is seven days old, so that a release that is found to be malicious in its first days is not picked up. The rule is in three places:

| Tool | Setting | File |
|---|---|---|
| uv | `exclude-newer = "7 days"` | `pyproject.toml` |
| pnpm | `minimumReleaseAge: 10080` (minutes) | `pnpm-workspace.yaml` |
| Renovate | `"minimumReleaseAge": "7 days"` | `.github/renovate.json` |

uv and pnpm apply the rule while resolving versions, so a release younger than seven days is not written to the lock file, even when that version is asked for by name.

## Installing a security fix sooner

Renovate opens a pull request for a vulnerability straight away, but the lock cannot be updated until the fixed release is seven days old. To install the fix sooner:

1. Read the advisory and the release, and check that the fixed release comes from the package's usual publisher.
2. Add an exception for that package only, with a comment that names the advisory:
   - uv: in `pyproject.toml` under `[tool.uv]`, add `exclude-newer-package = { "<package>" = "<date and time after the release>" }`.
   - pnpm: in `pnpm-workspace.yaml`, add the package to `minimumReleaseAgeExclude`, as `<package>@<fixed version>`.
3. Update the lock (`uv lock --upgrade-package <package>` or `pnpm update <package>`), run `scripts/check`, and merge the change.
4. Remove the exception after seven days, in a separate change.

## uv itself

The uv version is pinned in `required-version` in `pyproject.toml`. The same version is installed in the pipeline, because setup-uv reads it from there when no version is given. It is pinned because `tools/startup-files-allowed.txt` has the hash of the `_virtualenv.py` file that uv writes into each environment. Renovate updates it in a pull request that has to be reviewed. If the start-up file check fails, read the new `_virtualenv.py`, then update its hash in `tools/startup-files-allowed.txt` in the same pull request. After the merge, developers install the new version with `uv self update <new version>`, or with the package manager they used to install uv.

## Known vulnerabilities in the locked packages

The packages in `uv.lock` and `pnpm-lock.yaml` are checked with [OSV-Scanner](https://github.com/google/osv-scanner) in the workflow `.github/workflows/osv-scanner.yml`. OSV-Scanner is downloaded from its release page and checked against its SHA-256 in `tools/programs.txt`, like gitleaks. A lockfile that is added later is found too, because the checkout is scanned with its subfolders.

- On a pull request and in the merge queue, the check is called "OSV scan". It fails when a package has a known vulnerability rated high or critical and a fixed version exists, or when a package is a known malicious package. Other findings are listed in the job's log and do not stop the merge. When a new advisory is published for a package that is already merged, the check also fails on pull requests that do not change that package, until the package is updated.
- On main, and on the daily schedule at 03:41 UTC, the results of the job "OSV scan of main" are uploaded to code scanning, where they can be read in the repository's **Security and quality** tab. The same rule applies, so this job fails when a new advisory is published for a package that is already merged.

A finding is rated high or critical when its CVSS score is 7.0 or more, or when the advisory database's own label is HIGH or CRITICAL on one of its records. The label is read when there is a lower score too. A known malicious package, which has an ID or alias that starts with `MAL-`, fails the job whatever its severity, and whether or not there is a fixed version. The rule, with its details, is at the top of `tools/check_osv_results.py`.

When OSV-Scanner cannot read a lockfile, or logs another error, the job fails and the results are not judged. The error is in the job's log, above the line that starts with `run_osv_scanner:`. When OSV-Scanner finds no packages in `uv.lock` or `pnpm-lock.yaml`, the job fails too, because a lockfile in a format that OSV-Scanner does not know is read as empty. A lockfile that is added later has to be added to the `--lockfile` options in the workflow, and a test fails until it is.

To fix a finding, update the package to the fixed version. If the fixed release is younger than seven days, follow "Installing a security fix sooner" above. A known malicious package has to be removed, or replaced with a version that is not affected. When a finding does not apply to Franca and no fix can be installed yet, it can be ignored in an `osv-scanner.toml` file next to the lockfile, with a date when the exception ends (`effectiveUntil`). There is no such file yet. An entry looks like this:

```toml
[[IgnoredVulns]]
id = "GHSA-xxxx-xxxx-xxxx"
effectiveUntil = 2027-01-31
reason = "The affected function is not used by Franca."
```

An entry that ignores a vulnerability or a package needs an `effectiveUntil` date no more than 90 days after the day it is checked, and the older key `ignoreUntil` is not accepted. These rules are checked by `tools/check_osv_ignores.py`, which is run by `scripts/check` and in the pipeline. To keep an exception after its date, write a new date in a new pull request, so that the finding is looked at again.

A known malicious package cannot be ignored. An entry with an ID that starts with `MAL-` is refused by `tools/check_osv_ignores.py`. A malicious package can also be in the same group as an advisory with another ID, for example a GitHub advisory, and with an entry for that ID the malicious package would be left out too, because OSV-Scanner leaves out a group with all its IDs when one of them is ignored. For this reason both OSV jobs scan the lockfiles a second time with the `osv-scanner.toml` files left out, and fail when a package is a known malicious package, whatever the entries say. This scan is the step "Scan again with the ignore entries left out and check for malicious packages" in the job's log. Its other findings are not listed there, because they are judged in the first scan with the entries. Its results are not uploaded to code scanning, so on main a malicious package that is found only by this scan is reported in the job's log and not in the **Security and quality** tab, and the job fails.

## Updates of React Aria

React Aria is checked against the Content-Security-Policy in `infra/caddy/Caddyfile` (story E02-004), so an update of `react-aria-components` can stop in the pipeline for two reasons.

The `<style>` elements of React Aria are allowed by the hashes of their text in `style-src`. When an update changes that text, the Client job fails in `client/build/security-headers.test.ts`, and the new hashes are in the failure. To update them:

1. Open the failed Client job from the pull request's **Checks** tab, and find the lines with `'sha256-` under "the style hashes in the Content-Security-Policy".
2. Replace the two hashes in the Content-Security-Policy line of `infra/caddy/Caddyfile` with the new ones, in the same order.
3. Run `scripts/check client browser`, or push the change and wait for the Client and Browser tests jobs.

React Aria is also changed by a patch, `patches/react-aria@<version>.patch`, because one of its functions empties an element with `innerHTML`, which Trusted Types refuse. The patch names an exact version, so after an update the install stops with `ERR_PNPM_UNUSED_PATCH`. To make the patch again:

1. Run `pnpm patch react-aria@<new version>` and open the folder that is printed.
2. In `dist/private/live-announcer/LiveAnnouncer.mjs`, `.cjs` and `.js`, replace `innerHTML = ''` in `clear()` with `replaceChildren()`, as in the old patch. If the release has no `innerHTML = ''` there, the change is in React Aria itself: remove the entry under `patchedDependencies` in `pnpm-workspace.yaml` and delete the patch file instead.
3. Run `pnpm patch-commit` with the folder, delete the old patch file, and run `scripts/check client browser`. The browser test in `client/e2e/announcer.spec.ts` fails if the announcer still uses `innerHTML`.

## Updates of Storybook

Storybook is used for the component library in development and in the pipeline (story E13-004). It is not part of the app or of the container images. The packages `storybook`, `@storybook/react-vite` and `@storybook/addon-a11y` are pinned to one exact version, and Renovate updates them together in one pull request. A test in `client/src/components/stories/storybook-packages.test.ts` fails if their versions differ.

`pnpm-workspace.yaml` has an override that installs glob 14.0.6 under Storybook's docgen plugin (`@joshwooding/vite-plugin-react-docgen-typescript`), because the plugin asks for glob 13, which has advisories. When a Storybook update brings a plugin that no longer asks for glob 13, or no plugin at all, the same test fails in the Client check. To finish the update:

1. Remove the `overrides` entry for the plugin from `pnpm-workspace.yaml`, with its comment.
2. Run `pnpm install` and commit `pnpm-workspace.yaml` and `pnpm-lock.yaml`.
3. Remove the second test in `storybook-packages.test.ts`, and the sentence about the override in the Storybook rule of `.github/renovate.json`.
4. Run `scripts/check client`.

## Container images

The container images are built and scanned with Grype in the pipeline. A finding with a severity of high or critical stops the pipeline when a fixed version exists. The final stage of each image installs the operating system's security updates, so most findings in Debian or Alpine packages are fixed by building the images again. Renovate updates the base images.

When a finding does not apply to Franca and the fix is not released yet, it can be ignored in `.grype.yaml`, with a comment that says why it does not apply. A rule names the package version, so it stops applying when the package is updated. Remove a rule when the fixed version is in the image.

## Updates on the owner's PC

The parts of Franca on the owner's PC are updated without anything for the owner to do (story E01-018). The times are in UTC. In the Netherlands, 02:30 UTC is 03:30 in winter and 04:30 in summer, and 05:00 UTC is 06:00 in winter and 07:00 in summer.

| What is updated | When | How |
|---|---|---|
| The app, the web server (Caddy), the private network (Tailscale) and health monitoring (Gatus) | 02:30, when there is a new release | By the updater, as described in `infra/README.md` under "Updates" |
| The backup container | Straight after the app, when the release has a new backup image | By the updater, once no backup is running |
| The socket proxy and the updater itself | Straight after the backup, when their image has changed | By the hand-over container, described below |
| Debian's security updates and the fixes of Debian's point releases in the Franca system | 05:00 | By unattended-upgrades, Debian's own tool for this, started by a systemd timer |
| Docker Engine, containerd, the docker command and its compose plugin | 05:00 | By unattended-upgrades too, from Docker's package source. Docker is restarted by its packages when Docker Engine or containerd is upgraded, and not otherwise |

The Linux kernel of the Franca system comes with WSL, not with Debian, so it is not part of these updates. The PC is not restarted by any of them.

### The backup, the socket proxy and the updater after an update

After a successful night, with or without a new release, the containers of the backup, the socket proxy and the updater are compared with the images that the bundle names in `.env` and `compose.yaml`. A container that was made from another image is replaced. The steps are in this order:

1. The app and Caddy are started with the new release, and the app has to answer the health check with the new version. Otherwise the old release is put back (rollback), and nothing else is changed.
2. New Tailscale and Gatus images are started.
3. The backup's container is replaced. If restic is running in it, the updater waits up to 30 minutes, and if the backup is still running then, the replacement is left for the next night.
4. The updater writes the result of the night to its status file.
5. If the socket proxy or the updater has to be replaced, the updater starts a one-off container, the hand-over container, from the image of the updater that is running. After ten seconds, the hand-over container replaces the socket proxy and then the updater, and is removed when it has finished.

The updater cannot replace the socket proxy or its own container itself, because it reaches Docker through the socket proxy, and because stopping its container would end it halfway. For that reason the hand-over container reaches Docker through Docker's socket, and it has no network. Its command is fixed in `compose.yaml`. The updater can start a container like that through the socket proxy anyway, so the updater has no more power than before.

The hand-over container is made from the image of the updater that is running, not from the new one. That image was checked with cosign when it was installed, and its code has worked so far. If the new updater image is broken, the code that puts the old updater back is not part of it, so the updater that works is kept. A change to the hand-over itself is used from the release after the one that brings it.

When a new image of the backup or the updater does not start, the old image is written back to `.env` and started again. The result of the night is then `partly-updated`, and the owner is sent an alert. The release itself stays installed. The new image of that part is tried again with the next release that has one. A backup that was still running, or a hand-over container that could not be started, is tried again the next night, because `.env` still names the new image.

The socket proxy's image is named in `compose.yaml`, not in the release, and the updater does not change `compose.yaml`. A new socket proxy image is therefore installed when the owner runs the installer again. A backlog story is to name `compose.yaml` in each release (audit finding OPS-08).

### The security updates of the Franca system

The installer installs unattended-upgrades and writes its settings to `/etc/apt/apt.conf.d/52franca-unattended-upgrades`. Debian's own list of package sources for unattended-upgrades is replaced there by Franca's list:

- Debian's security updates and Debian's point releases
- Docker's package source, which the installer added when it installed Docker

apt's own timers for updates are switched off in the same file, so that the updates are installed at Franca's time.

Two systemd timers are added in the Franca system:

| Timer | When | What it starts |
|---|---|---|
| `franca-system-updates.timer` | 05:00 | A wait while a backup or an update is running, then `apt-get update` and `unattended-upgrade`, and a check that Docker runs if Docker Engine or containerd has changed |
| `franca-system-updates-report.timer` | Each hour | A report of the state to health monitoring |

05:00 is 90 minutes after the nightly backup starts at 03:30, and the backup can take up to an hour on the night of the monthly restore test. If the update or backup time is changed in `.env`, keep both at 03:30 or earlier.

When Docker Engine or containerd is upgraded, their packages restart Docker during `unattended-upgrade`. The updater or the hand-over container would fail if Docker were restarted while they give it commands. So `unattended-upgrade` is not started while restic, cosign or Docker Compose is running in the Franca system, which means that a backup, an update or the hand-over container is at work. The processes of the containers can be seen from the Franca system. They are looked for every minute for up to 30 minutes. If one of these programs is still running then, the updates are put off to the next night, and the result is `postponed`. After the update, Docker is started if it is not running.

Docker has live restore switched on, so the containers keep running while Docker is restarted. The ports on the PC's loopback address, such as the dashboard at http://127.0.0.1:8081, are closed for the few seconds that Docker takes to start again.

The result of the last night is in `/var/lib/franca/system-updates.json` in the Franca system. unattended-upgrades keeps its own log in `/var/log/unattended-upgrades/`.

### What the owner sees

When the updates work, the owner sees nothing. On the dashboard at http://127.0.0.1:8081, the group **Nightly** has a line for **Update** and a line for **System updates**.

An alert is sent to the owner's phone through ntfy in these cases:

| Alert | When it is sent |
|---|---|
| Nightly/Update | The update failed or was rolled back, a new image of the backup, the socket proxy or the updater did not start (`partly-updated`), there has been no successful night for 26 hours, or the updater has stopped |
| Nightly/System updates | A package source could not be read, unattended-upgrade failed, Docker did not start again, there has been no successful night for 50 hours, or there has been no report for two hours. One night that was put off (`postponed`) is not an alert, and two in a row are |

`docs/health-alerts.md` says what to do when an alert arrives.

## Images, source code, programs and the browser pinned by digest, commit or hash

A tag such as `python:3.14.10-slim-trixie` or `v0.19.1` can be moved to other content after it is published. So the images, source code and programs that Franca is built with are pinned as shown here:

| What | How it is pinned | Updated by Renovate through |
|---|---|---|
| Base images in the Dockerfiles, including `COPY --from` images such as uv | `image:tag@sha256:...` | The Dockerfile manager |
| Helper images in `infra/compose.yaml` | `image:tag@sha256:...` | The Compose manager |
| Images in the scripts and workflows, including the BuildKit builder of the release | `image:tag@sha256:...` with a `# renovate: image` comment | The custom managers in `.github/renovate.json`. Updates to the BuildKit image are reviewed before they are merged, because the signed images are built in it |
| Source code cloned in the Dockerfiles | The release tag, and a check of the commit it points to | The custom manager for cloned sources. These updates are reviewed before they are merged |
| Chromium for the browser tests | Playwright's image, by digest | Grouped with `@playwright/test`, because the versions have to match |
| pnpm | The version and its SHA-512 in `packageManager` in `package.json`. The hash is checked by Corepack in the pipeline and in `caddy.Dockerfile` | The npm manager |
| Node.js in the pipeline | The version in `.nvmrc`, the same as the Node image in `caddy.Dockerfile`, and the two are updated together | The nvm and Dockerfile managers |
| gitleaks (in the pipeline and by `scripts/check`), and Grype, Syft, OSV-Scanner and PSScriptAnalyzer (in the pipeline) | The version and the SHA-256 of the release file in `tools/programs.txt`. The download is checked by `tools/install_program.py` | The custom manager for `tools/programs.txt`, which updates the version and the hash together. These updates are reviewed before they are merged (see below) |
| Pester, downloaded in the pipeline | The version and the SHA-256 of the `.nupkg` file in `tools/programs.txt` | The custom manager for PowerShell Gallery modules. Renovate updates the version, and the hash is updated with `tools/update_pester_hash.py` (see below). These updates are reviewed before they are merged |
| cosign in the installer | The version in the address and the SHA-256 of the file | The custom manager for the installer's programs, which updates the version and the hash together. The download is checked against the hash in the Container bundle job. These updates are reviewed before they are merged |
| GitHub Actions | The full commit SHA, with the tag in a comment | The GitHub Actions manager. The actions are updated together in one pull request. When the pull request updates an action that is used in `release.yml`, it is reviewed before it is merged, because the release jobs build, sign and attest the images |
| Semgrep, in the pipeline and by `tools/run-semgrep.sh` | The version and the SHA-256 of each file in `tools/semgrep/uv.lock` | The PyPI and uv managers. These updates are reviewed before they are merged (`docs/code-scanning.md`) |
| The Semgrep registry's rules | The commit in `rules_commit` in `tools/run-semgrep.sh` | The custom manager for that line, once a month. These updates are reviewed before they are merged, and the person who reviews checks that the commit is at least seven days old |

Franca's own images are named by digest in the release file, which is read by the installer and the updater.

Renovate reads the hash of a program from GitHub by finding the release file that has the current hash, and writes the hash of the same file in the new release. This is done with Renovate's `github-release-attachments` datasource, which has release dates, so the seven-day rule applies.

A download by `tools/install_program.py` that fails with a connection error, a timeout, HTTP 429 or HTTP 5xx is tried again after 5 seconds and again after 15 seconds. A download that fails with HTTP 403 for an address on the PowerShell Gallery (`www.powershellgallery.com` or `cdn.powershellgallery.com`), before or after redirects, is tried again in the same way, because the gallery has refused a request once and accepted it on the next run. Before a new try, a line with the address, the reason and the number of the try is written to standard error, which is the job's log in the pipeline. Other HTTP errors, and a download with another hash, fail at once.

### Updates to the pinned programs are reviewed

Grype and Syft run in the release job that signs the images, cosign checks the signatures of Franca's images, and gitleaks, OSV-Scanner, PSScriptAnalyzer and Pester check the code. With a hash pin, a release file that is replaced after it is published is noticed, and a bad release that is still there after seven days is not. For this reason Renovate does not merge updates to these programs. Its pull requests have the label `needs-review` and wait for a person, who reads the release notes and checks that the release comes from the usual publisher before merging. A pull request that changes the hash of a program without changing its version means that a release file was replaced, and is not merged either.

The speech models are pinned by hash in the same way, in `speech/models.txt` (story E09-011, decision record 0005). They are downloaded by `speech/runtime_test/fetch_models.py`, which also refuses a file that the server dates less than seven days ago. Renovate does not update the models. A person changes a line, checks the release and its date, and the change is reviewed before it is merged.

### Updating the hash of Pester

These steps are for the developer who does the weekly maintenance.

Pester is published on the PowerShell Gallery and not as a GitHub release file, and Renovate cannot read a hash from the gallery. When Renovate updates Pester's version in `tools/programs.txt`, the hash on that line is still the old one, and the job "Server, contracts and tools" fails with a message that has both hashes. To finish the pull request:

1. Check out the Renovate branch of the pull request.
2. Run this from the root of the checkout:

   ```sh
   python3 -I tools/update_pester_hash.py
   ```

   The new `.nupkg` file is downloaded, and its SHA-512 is compared with the package hash that the gallery publishes for that version.
3. If the message starts with "The gallery's hash matches", the SHA-256 has been written on the Pester line of `tools/programs.txt`. Commit that change to the Renovate branch, push it, and wait for the checks to pass. Then review and merge the pull request as in the previous section.
4. If the message starts with "The hashes do not match", stop. Nothing has been written. Do not merge the pull request. Open an issue in the Franca repository with the message, the version and the address of the pull request.

### Images from registries other than Docker Hub

Renovate reads release dates from Docker Hub only. The images on other registries are handled like this:

| Image | How the seven-day rule is applied |
|---|---|
| `lscr.io/linuxserver/socket-proxy` | The same image, with the same digests, is published on Docker Hub as `linuxserver/socket-proxy`. Renovate looks up versions and digests there (`overridePackageName` in `.github/renovate.json`), so the rule applies. The socket proxy can reach the Docker socket, so its updates are reviewed before they are merged |
| `ghcr.io/astral-sh/uv` | The same, with `astral/uv` on Docker Hub. uv updates are reviewed before they are merged for another reason (see "uv itself") |
| `mcr.microsoft.com/playwright` | Not applied, because the image is on mcr.microsoft.com alone and has no release date. This is the reviewed-update exception. Its updates are reviewed before they are merged, and an update cannot be merged before the matching `@playwright/test` update, which waits seven days, because the two versions are compared in `infra/tests/test_browser_image.py` |

The digests were compared on 27 November 2026 (socket-proxy 3.4.8-r0-ls107 and uv 0.11.32 had the same digest on both registries). If the digests on the two registries ever differ, the Renovate pull request for that image fails in the Container bundle job, because the bundle cannot be pulled. Do not merge it, and ask the developer to remove the `overridePackageName` rule for that image.

`tools/check_pins.py` is run with the server's tests and in the Container bundle job, and fails when an image has no digest, a pinned image in a Python script or workflow has no `# renovate: image` marker, or a cloned source has no commit check. Renovate adds the digest when it updates an image. To add one by hand, run this on a computer with Docker and access to the registries, and copy the digests that are printed into the files:

```sh
python3 -I tools/check_pins.py --resolve
```

The same command is run in the Container bundle job, so the digests can also be read from its log.

## Allowed endpoints in the pipeline

The jobs in the pipeline start with Harden-Runner, which is in block mode (stories E01-013 and E01-015). A connection from a job to a host that is not on the job's list of allowed endpoints is refused. The list is `allowed-endpoints` under the Harden-Runner step of that job, in the workflow file in `.github/workflows/`. Some of GitHub's own hosts, such as the storage for logs and artifacts, are allowed by Harden-Runner without being listed. The GitHub hosts that a job calls, such as github.com, are listed anyway. The lists of the jobs in `release.yml` were taken from the logs of the v0.1.0 release, which was made in audit mode. When a release job needs a host that is missing from its list, the release run fails. A failed run is finished as described in `docs/verifying-releases.md`, under "When a release run fails". A job that calls a reusable workflow cannot have a Harden-Runner step of its own, and there is no such job in the pipeline.

After a change that adds a new place to download from, such as a package index or an image registry, a job can fail because a connection was refused. To find the host and add it:

1. Open the failed job from the pull request's **Checks** tab, and open the step **Post Run step-security/harden-runner** at the end of the job's log.
2. The blocked host is given on the lines with `domain not allowed:` or `ip address dropped:`. Each connection is on a line starting with `endpoint called`, with the name of the program that made it.
3. Check that the job needs the host. A call for telemetry or an update check can stay blocked if the job passes without it.
4. In a pull request, add the host as `host:port` (for example `files.pythonhosted.org:443`) to the list of that job, in alphabetical order, one per line. A wildcard such as `*.data.mcr.microsoft.com:443` is accepted for hosts that change from run to run. Keep a wildcard as narrow as you can, and do not add a whole cloud domain such as `*.amazonaws.com`. Say in the pull request why the host is needed.

The check in `tools/check_harden_runner.py` is part of `scripts/check python`, which is run on a computer and in the job "Server, contracts and tools". A job with no Harden-Runner step, or with Harden-Runner in audit mode, is reported as a problem, and so is a list that is empty or out of order. A job that calls a reusable workflow is reported too, unless it is on the list of exceptions at the top of the check, with a reason. There are no exceptions at the moment. The list of endpoints is written as a folded block (`allowed-endpoints: >`), because Harden-Runner reads the endpoints as one line with spaces between them. A list in a `|` block is reported too.
