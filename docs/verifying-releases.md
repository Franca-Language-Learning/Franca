# Checking a release

Each release image is signed in the release workflow (`.github/workflows/release.yml`) with cosign, without a long-lived key. The signature records which workflow and which tag built the image. The images also have a signed SBOM (the list of packages in the image) and signed build provenance.

The signature is checked by the updater before a release is installed (story E01-007). The SBOM and the build provenance are not checked by the updater. "What the updater checks" below has the details. To run the checks by hand, you need [cosign](https://docs.sigstore.dev/cosign/system_config/installation/) 3.0 or later and the [GitHub CLI](https://cli.github.com/). The images are signed with cosign 3, and the signature is stored in a format that older versions of cosign do not look for. The image names with their digests are listed in the notes of each release on GitHub. In the commands below, put the release's version in place of `<version>`, for example `v0.1.0`, and the image's digest in place of `<digest>`.

## Signature

```sh
cosign verify ghcr.io/franca-language-learning/franca-app@sha256:<digest> \
  --certificate-identity 'https://github.com/Franca-Language-Learning/Franca/.github/workflows/release.yml@refs/tags/<version>' \
  --certificate-oidc-issuer https://token.actions.githubusercontent.com
```

The check passes only for an image signed by the release workflow of this repository, in the run for that version's tag. This is the same check as the updater's.

## Build provenance and SBOM

```sh
gh attestation verify oci://ghcr.io/franca-language-learning/franca-app@sha256:<digest> \
  --repo Franca-Language-Learning/Franca \
  --cert-identity 'https://github.com/Franca-Language-Learning/Franca/.github/workflows/release.yml@refs/tags/<version>'

gh attestation verify oci://ghcr.io/franca-language-learning/franca-app@sha256:<digest> \
  --repo Franca-Language-Learning/Franca \
  --cert-identity 'https://github.com/Franca-Language-Learning/Franca/.github/workflows/release.yml@refs/tags/<version>' \
  --predicate-type https://spdx.dev/Document/v2.3
```

The first command checks the build provenance and the second the SBOM. With `--cert-identity`, a check passes only for an attestation made by the release workflow in the run for that version's tag. An attestation made by the same workflow file on a branch, or by another workflow of the repository, does not pass.

For the web server image, use `franca-caddy` in place of `franca-app`.

## What the updater checks

The newest ten releases on GitHub are read each night by the updater, and by the installer when Franca is installed. Drafts and pre-releases are skipped, and so are releases whose tag is not a version in the form `v1.2.3`. Of the others, the release with the highest version is taken. When Franca is already installed, a release that is not newer than the installed version, or than the newest version ever installed, is not installed. For the release that is taken, these things are checked before anything is changed:

- The image lists (the `digest-<image>.txt` attachments) are downloaded from this repository's release page.
- Each image is named by its digest, in this repository's packages on ghcr.io. The app and web server images have to be there. The installer needs all six images.
- Each image has a cosign signature made by the release workflow of this repository in the run for that version's tag, with GitHub's OpenID Connect issuer, as in the command under "Signature" above. An image whose signature does not pass is not pulled, and the release is not installed.
- After the update, the app has to answer the health check with the new version. If it does not, the old version and its database are put back.

When the release with the highest version cannot be checked, for example because an image has no valid signature, nothing is installed, and the check is made again the next night. Each failed night is reported to the health monitoring, and when health monitoring is on, the alert *Nightly/Update* is sent (see `docs/health-alerts.md`). A lower release is not installed in its place. Updates are installed again when a newer release passes the checks, or when the faulty release is deleted or marked as a pre-release on GitHub. Until then, Franca cannot be installed with the installer either.

These things are not checked by the updater:

- The build provenance and the SBOM attestations. The signature shows that the image was signed by the release workflow in the run for that tag, so a person who wants the provenance or the SBOM checks them by hand with the commands above.
- Which commit the tag points to. The signature names the tag, not the branch that the tagged commit is on.
- The vulnerability scan. It is run in the release workflow before any image is pushed, and is not repeated on the PC.
- The build provenance of the installer package and of the GPL source attachments.

## Checking the installer package

The installer package (`franca-installer.zip`) has build provenance, made by the release workflow. With the GitHub CLI, in the folder where the file was downloaded:

```sh
gh attestation verify franca-installer.zip \
  --repo Franca-Language-Learning/Franca \
  --cert-identity 'https://github.com/Franca-Language-Learning/Franca/.github/workflows/release.yml@refs/tags/<version>'
```

There is also a checksum file, `franca-installer.zip.sha256`, in each release. It has the SHA-256 of the package. The checksum shows that the download is complete and not changed, but it is published on the same page as the package, so it does not show who made the package. To check it without the GitHub CLI, download both files into one folder and follow these steps.

On Windows:

1. Open the folder in File Explorer, click the address bar, type `powershell` and press Enter.
2. Paste this command and press Enter:

   ```powershell
   (Get-FileHash franca-installer.zip -Algorithm SHA256).Hash -eq (Get-Content franca-installer.zip.sha256).Split(' ')[0]
   ```

3. If `True` is shown, the package matches the checksum. If `False` is shown, delete both files and download them again.

On Linux, in the folder:

```sh
sha256sum -c franca-installer.zip.sha256
```

The check passes when `franca-installer.zip: OK` is shown. On macOS, the command is `shasum -a 256 -c franca-installer.zip.sha256`.

## Licence notices

The release workflow builds and publishes six images: `franca-app`, `franca-caddy`, `franca-updater`, `franca-backup`, `franca-tailscale` and `franca-status`. The Franca authors have to pass on the licence notices of the third-party software in these images. The image of the socket-proxy container, in the updates profile, is LinuxServer's. It is pulled from lscr.io by digest, as LinuxServer publishes it, so the notices for it are LinuxServer's.

There is a licence folder, `/usr/share/licenses/franca/`, in each published image. Franca's `LICENSE` and `NOTICE` are in it, with a `README.txt` about the folder. The third-party licence files in it are listed in this table:

| Image | Third-party licence files in the folder |
|---|---|
| app | `python/`: the licence files of the Python packages in `/app/.venv`, with a list in `python/packages.txt`, and the SBOMs of packages with compiled libraries |
| caddy | `client/THIRD-PARTY-LICENSES.txt`: the JavaScript packages in the web client. `caddy/`: the Go modules in Caddy. `alpine/`: the Alpine packages |
| updater | `docker/`, `docker-compose/` and `cosign/`: the Go modules in those programs |
| backup | `restic/`: the Go modules in restic |
| tailscale | `tailscale/`: the Go modules in Tailscale. `alpine/`: the Alpine packages |
| status | `gatus/`: the Go modules in Gatus. `alpine/`: the Alpine packages |

The client's file is also served at `/THIRD-PARTY-LICENSES.txt`. To read a file in an image:

```sh
docker run --rm --entrypoint cat ghcr.io/franca-language-learning/franca-app@sha256:<digest> /usr/share/licenses/franca/python/packages.txt
```

### How the files are made

- `THIRD-PARTY-LICENSES.txt` is written during the client build by a Vite plugin in `client/build/third-party-licenses.ts`. It has the name, version, licence and licence files of the npm packages whose code is in the bundle. After the build, the file is compared with the packages in the source maps (`client/build/check-third-party-licenses.ts`), and the build fails if a package is missing.
- In the app image, the licence files in the `.dist-info` folders of the installed packages are copied by `tools/collect_python_licenses.py`. Some wheels contain compiled libraries from other projects: cryptography has OpenSSL and Rust libraries, and pydantic_core and rpds-py have Rust libraries. These libraries are listed, with their licence names, in an SBOM in the package's `.dist-info/sboms/` folder, which is copied too. The packages do not include the licence texts of these libraries.
- After a Go program is built for an image, the licence files of the modules in the program are copied from Go's module cache by `tools/collect-go-licenses.sh`. The script reads the modules from the program's build information, so it fails for a program without module information. Docker builds its docker command in GOPATH mode, and a program built that way has no module information. The docker command is therefore built in the updater image from the docker/cli release, in module mode from its vendor folder. Its modules are downloaded for their licence files.
- The image build stops when a package or module has no licence file. A Go module version whose licence is stated in another file, such as its README, is listed with that file in `tools/go-licence-statements.txt`.
- In the Alpine images, the installed packages are listed with their licence names in `alpine/packages.txt` by `tools/collect-alpine-licenses.sh`. Licence files in `/usr/share/licenses/` are copied too. Most Alpine packages are published without licence files, or with them in a `-doc` package, and the `-doc` packages are not installed. The script stops if apk's package database is missing or empty.

The Dockerfiles are checked for these steps by `infra/tests/test_image_licenses.py`. The test fails if a file is copied into a final stage from another image or downloaded there, or if a program is copied from a build stage without a licence step for that program. The folder in the built images is checked by `infra/tests/test-bundle.sh` in the *Container bundle* job, and its files are listed in the job's log.

### Software from the base images

The app, backup and updater images are based on Debian, and the other three on Alpine Linux. Debian packages already have their copyright files in `/usr/share/doc/<package>/copyright`, so they are left as they are. Python packages that came with the Debian-based Python image, such as pip, have their licence files in `/usr/local/lib/python3.14/site-packages/<package>.dist-info/`. Alpine packages have their licence names in `/lib/apk/db/installed`, and they are listed in `alpine/packages.txt` in the licence folder. None of the Alpine packages in these images has licence files at present.

Some base-image packages are under the GNU GPL or LGPL, such as bash in Debian and BusyBox in Alpine. Their source code is attached to each release, as described in the next section, and the README in the licence folder points to it. None of Franca's own code in the published images is under the GPL. The `speech/` folder is GPL-3.0-or-later, but the speech container is built in a later story and is not in these images. When it is published, its image needs an offer of the source code of Franca's speech code, for example the release tag, and of the GPL programs in the image, such as espeak-ng.

## Source of the GPL and LGPL packages

Under the GNU GPL and LGPL, the source code of the base-image packages under these licences (see "Software from the base images" above) has to be made available to those who receive the programs. The product owner decided on 28 November 2026 that this source is published with each release, so that no written offer of the source is needed.

These files are attached to the release on GitHub:

| File | What is in it |
|---|---|
| `franca-<version>-gpl-source-<distribution>-<release>.tar` | The source of the packages under the GPL, LGPL or AGPL in the images built on that release, for example `debian-13` for app, updater and backup. There is a folder for each source package, at the version in the images. There are also `MANIFEST.tsv`, which names the images that have each file, and `images/<image>.packages.json`, the list that the files of each image were downloaded from. |
| `franca-<image>-<version>-gpl-source.manifest.tsv` | The files of one image: the archive that each file is in, and its package, version, licence, size, SHA-256, what it was checked against, and the address it was downloaded from. |

The images that share a base image have mostly the same packages, so their files are in one archive. Each image's manifest lists what is in that image.

For a Debian package, the folder is `debian/<source package>_<version>/`. It has the `.dsc` file and the archives named in it, which are the files that `apt-get source` downloads. For an Alpine package, the folder is `alpine/<origin>-<version>/`. It has the folder of the origin in the aports repository (the `APKBUILD`, the patches, and the install and trigger scripts), and the source archives that the `APKBUILD` names.

In each image, the licence folder (see "Licence notices" above) has `SOURCE.txt` with the address of the image's release page, `https://github.com/Franca-Language-Learning/Franca/releases/tag/<version>`, and its `README.txt` names these attachments. Releases and their attachments are kept as long as their images can be pulled from ghcr.io.

The archives and manifests have build provenance, made by the release workflow. With the GitHub CLI, in the folder where the files were downloaded:

```sh
gh attestation verify franca-<version>-gpl-source-debian-13.tar \
  --repo Franca-Language-Learning/Franca \
  --cert-identity 'https://github.com/Franca-Language-Learning/Franca/.github/workflows/release.yml@refs/tags/<version>'
```

### How the source is found

In the release workflow, `tools/gpl-source-bundle.sh` is run in the `build` job for each image, after the image is built and scanned. `tools/pack_gpl_sources.py` then makes the attachments in the `pack` job. The images are pushed to ghcr.io in the `publish` job, after both have passed for all six images, so there is nothing on ghcr.io after a failure in either of them. A failure after the pushes is described in "When a release run fails" below.

1. The packages are read from the image's SBOM by `tools/list_gpl_packages.py`. A Debian or Alpine package is listed when its declared and concluded licences, read together, name the GPL, LGPL or AGPL, in any version, with or without an exception, and also in a combined licence such as `MIT AND GPL-2.0-only` or `BSD-3-Clause OR GPL-2.0-only`. Syft gives a Debian package every licence in its copyright file, so a package is also listed when a small part of it is under the GPL (openssl is an example). The packages are grouped by source package, with the source version. The OS source packages that are not listed are printed in the job's log with their licences.
2. The image's package database (`/var/lib/dpkg/status` or `/lib/apk/db/installed`) is compared with the SBOM. When an installed source package is missing from the SBOM, the step fails.
3. When Syft cannot match a Debian copyright file to licence identifiers, the SBOM names the file by its SHA-256 and leaves its text out. Such a package, and a package with no licence at all, needs a licence in `tools/gpl_licence_reviewed.txt`, unless another of its licences is in the GPL family. The licence there is read from the copyright file by a person. Each one without it is shown as a warning on the run's summary page, and the step fails. A changed copyright file has another SHA-256, so it needs a new review. At present the list has gcc-14 (the GCC runtime libraries) and libxcrypt, and debian-archive-keyring.
4. The source is downloaded by `tools/fetch_gpl_sources.py`. Debian source packages are downloaded from deb.debian.org, or from snapshot.debian.org when the version is no longer on deb.debian.org. For Alpine, the aports folder is downloaded from gitlab.alpinelinux.org at the commit that the package was built from, which is recorded in the image's package database. The source archives are downloaded from distfiles.alpinelinux.org, from the folder of the Alpine branch and then from the `edge` folder. When an archive is not on distfiles.alpinelinux.org, it is downloaded from the address in the `APKBUILD`.
5. The files are checked against the checksums in the `.dsc` file or the `APKBUILD`. The `.dsc` file and the `APKBUILD` are taken as they are from deb.debian.org and gitlab.alpinelinux.org over HTTPS, and checked against the source version or the pkgver and pkgrel in the image. The files from snapshot.debian.org are also checked against their SHA-1. The install and trigger scripts in an aports folder have no checksum in the `APKBUILD` and are checked by the commit only. When the exact source of a package cannot be found, there is an error that names the package. A file of another version is not used in its place.

The same scripts are run in the *Container bundle* job on the images built there, once a week and on pull requests that change these scripts or the workflows. Nothing is attached. A package whose source cannot be found is then seen before a release. Pull requests that update the images are not held up by this step, because the servers with the source are sometimes slow or refuse downloads for a while.

## Making a release

A release is made by pushing a version tag, such as `v0.1.0`, to GitHub. The tag starts the release workflow. No release is made for other tags, such as `v0.2.0-rc1`, because the updater would skip a release with that tag. When the workflow's jobs have passed, the images are on ghcr.io and the release is on the repository's *Releases* page. Because of the tag ruleset "Version tags", a `v` tag can be made or deleted by people with the Admin role on the repository and by the organisation's owners only. The product owner has the Admin role. Below, `<version>` is the version, for example `v0.1.0`.

### Making the tag with GitHub Desktop

1. Open GitHub Desktop. If the Franca repository is not in it yet, choose *File* > *Clone repository*, select Franca-Language-Learning/Franca on the *GitHub.com* tab, and choose *Clone*.
2. In the bar at the top, open *Current branch* and choose *main*.
3. In the bar at the top, choose *Fetch origin*. If the button then shows *Pull origin*, choose it too, so that the latest commits on main are on your computer.
4. In the left sidebar, choose the *History* tab. The commit at the top is the latest commit on main, which is normally the merge of the last pull request.
5. Right-click that commit and choose *Create Tag…*.
6. In the *Create a Tag* dialog, type the version, for example `v0.1.0`, and choose *Create Tag*.
7. In the bar at the top, choose *Push origin*. The tag is pushed to GitHub with it. If GitHub refuses the push because of a rule, the GitHub account in GitHub Desktop does not have the Admin role on the repository.

To release a commit other than the latest one, right-click that commit in step 5.

### Making the tag with git commands

1. In a terminal, in your checkout of the repository, run `git fetch origin`.
2. Run `git tag <version> origin/main`. This tags the latest commit on main. To release another commit, use its ID in place of `origin/main`. On GitHub, the IDs are on the repository's *Commits* page, which is opened from the number of commits on the repository's main page. The copy button next to a commit copies its full ID.
3. Run `git push origin <version>`. If the push is refused because of a rule, the GitHub account in use does not have the Admin role on the repository.

### Following the run

1. On GitHub, open the repository's *Actions* tab and choose the *Release* workflow in the left sidebar. The run for the tag is at the top of the list. Open it.
2. If the run shows *Review deployments*, choose it, select *release* and choose *Approve and deploy*. This happens when the `release` environment has required reviewers in the repository's settings, and it can happen twice: before the *Publish* jobs and before the *GitHub release* job.
3. When all the jobs have a green tick, the release is on the repository's *Releases* page. If a job has a red cross, see "When a release run fails" below.

### Making the images public after the first release

The six packages on ghcr.io are created by the first release: franca-app, franca-caddy, franca-updater, franca-backup, franca-tailscale and franca-status. A new package is private. The updater and the installer download the images without signing in to GitHub, so they can only download public packages. The *GitHub release* job prints a warning titled "Image not public" for each image that cannot be downloaded without signing in. After the first release, do these steps for each of the six packages:

1. On GitHub, open the organisation's main page (Franca-Language-Learning) and choose the *Packages* tab.
2. Choose the package, for example franca-app.
3. Check that the package page names the repository Franca-Language-Learning/Franca. If it does not, choose *Connect repository* below the package versions, select the Franca repository and choose *Connect repository*. The release workflow pushes with the repository's own token and labels the images with the repository's address, so the package is normally connected already.
4. Choose *Package settings*, on the right of the package page.
5. Under *Danger Zone* at the bottom of the page, choose *Change visibility* and choose *Public*. Type the package's name and choose *I understand the consequences, change package visibility*. A public package cannot be made private again.

If *Public* cannot be chosen, the organisation does not allow public packages. An organisation owner allows them with these steps, and then does step 5 again:

1. On GitHub, open the organisation's main page and choose *Settings*.
2. In the left sidebar, choose *Packages*.
3. Under *Package creation*, select *Public* and choose *Save*.

The packages stay public for later releases, so these steps are needed once.

### When a release run fails

How a failed run is finished depends on the job that failed. The jobs of a run are shown when the run is opened on the *Actions* tab.

A job can also fail because a connection was refused. The jobs of the release workflow can connect only to the hosts on their lists (story E01-015), and the lists were taken from the v0.1.0 release. A later release can need a new host, for example after a change to a base image, or when the source of an Alpine package is not on distfiles.alpinelinux.org. To see whether this is the cause, open the failed job and open the step *Post Run step-security/harden-runner* at the end of its log. A refused host is on a line with `domain not allowed:`. Add the host to the job's list in a pull request, as described in `docs/package-updates.md` under "Allowed endpoints in the pipeline". *Re-run failed jobs* is no help here, because a re-run is made with the workflow file as it was at the tag, with the old list. When the pull request is merged, release the fix with the next version. After a failure in a *Publish* job or in the *GitHub release* job, first delete the images with the failed version's tag from ghcr.io, as described at the end of this section.

There is nothing on ghcr.io after a failure in a *Build* job or in the *GPL source attachments* job. *Re-run failed jobs* is not used then, because the build jobs that were cancelled may already have uploaded some of their files. When the cause has been fixed, release the fix with the next version, for example `v0.1.1`, as in "Making a release". The tag of the failed version stays on GitHub without a release, which does no harm.

To use the same version again, the tag has to be deleted first. GitHub Desktop cannot delete a tag that is on GitHub, so this needs git commands:

1. In a terminal, in your checkout of the repository, run `git push origin --delete <version>` and then `git tag -d <version>`.
2. Make the tag again as in "Making the tag with git commands". When the fix is a new commit on main, `origin/main` is that commit after `git fetch origin`.

After a failure in a *Publish* job or in the *GitHub release* job, there can be images on ghcr.io with no release. The *Publish* jobs are not cancelled when one of them fails, so the other images are signed and given the version's tag. The image is pushed without a tag, and the version's tag is added after the signature and the attestations. The image of a failed *Publish* job can therefore be on ghcr.io without a tag, and with or without its signature and attestations. Its digest is in the log of the job's *Push* step, on the line that starts with `Pushed`. These images are not offered by the updater or the installer, which read the releases on GitHub, and the updater refuses an unsigned image. Their source is in the run's `gpl-attachments` artifact, which is deleted 7 days after the run. To finish the release within those 7 days:

1. If the *GitHub release* job failed, open the repository's *Releases* page. If there is a draft release for the version, open it and delete it.
2. Open the run on the *Actions* tab. At the top right, open the *Re-run jobs* menu, choose *Re-run failed jobs*, and confirm with *Re-run jobs*. A push of an image that is already on ghcr.io gives the same digest.

If the run cannot be finished within the 7 days, delete the images of the run from ghcr.io before the artifacts are deleted. Their source is not attached anywhere else. This needs admin access to the packages, which the product owner has. For each of the six packages that has a version with the version's tag, or a version without a tag whose digest is in the log of a failed *Publish* job:

1. On GitHub, open the organisation's main page and choose the *Packages* tab.
2. Choose the package, for example franca-app.
3. Under *Recent Versions*, choose *View and manage all versions*.
4. Find the version with the version's tag, or the version listed under the digest from the job's log. Open the menu with three dots to the right of it and choose *Delete version*.
5. Type the package's name to confirm, and choose *I understand the consequences, delete this version*.

The versions named `sha256-…` next to it are its signature and attestations, and they can be left. If there is a draft release for the version, delete it as in step 1 above. Then release the fix with the next version, as described above for a failed build.

## What else is checked in the release workflow

- The images are scanned with Grype in the `build` job. No image is pushed if one of them has a known vulnerability of high or critical severity that has a fix.
- The SBOM is made with Syft and is attached to the GitHub release as well.
- The same scan runs on every pull request, in the *Container bundle* job.
