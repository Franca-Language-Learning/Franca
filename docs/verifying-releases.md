# Checking a release

Each release image is signed in the release workflow (`.github/workflows/release.yml`) with cosign, without a long-lived key. The signature records which workflow and which tag built the image. The images also have a signed SBOM (the list of packages in the image) and signed build provenance.

The updater runs the same checks before it installs a release (story E01-007). To run them by hand, you need [cosign](https://docs.sigstore.dev/cosign/system_config/installation/) and the [GitHub CLI](https://cli.github.com/). The image names with their digests are listed in the notes of each release on GitHub.

## Signature

```sh
cosign verify ghcr.io/franca-language-learning/franca-app@sha256:<digest> \
  --certificate-identity-regexp '^https://github\.com/Franca-Language-Learning/Franca/\.github/workflows/release\.yml@refs/tags/v[0-9]+\.[0-9]+\.[0-9]+$' \
  --certificate-oidc-issuer https://token.actions.githubusercontent.com
```

The check passes only for an image signed by the release workflow of this repository, for a version tag.

## Build provenance and SBOM

```sh
gh attestation verify oci://ghcr.io/franca-language-learning/franca-app@sha256:<digest> \
  --repo Franca-Language-Learning/Franca \
  --signer-workflow Franca-Language-Learning/Franca/.github/workflows/release.yml

gh attestation verify oci://ghcr.io/franca-language-learning/franca-app@sha256:<digest> \
  --repo Franca-Language-Learning/Franca \
  --predicate-type https://spdx.dev/Document/v2.3
```

For the web server image, use `franca-caddy` in place of `franca-app`.

## Checking the installer package

The installer package (`franca-installer.zip`) has build provenance, made by the release workflow. With the GitHub CLI, in the folder where the file was downloaded:

```sh
gh attestation verify franca-installer.zip \
  --repo Franca-Language-Learning/Franca \
  --signer-workflow Franca-Language-Learning/Franca/.github/workflows/release.yml
```

## Source of the GPL and LGPL packages

The images are built on Debian and Alpine Linux base images. Some of the packages in them are licensed under the GNU GPL or LGPL, for example glibc in Debian and BusyBox in Alpine. Under these licences, the source code has to be made available to those who receive the programs. The product owner decided on 28 November 2026 that this source is published with each release, so that no written offer of the source is needed.

These files are attached to the release on GitHub:

| File | What is in it |
|---|---|
| `franca-<version>-gpl-source-<distribution>-<release>.tar` | The source of the packages under the GPL, LGPL or AGPL in the images built on that release, for example `debian-13` for app, updater and backup. There is a folder for each source package, at the version in the images. There are also `MANIFEST.tsv`, which names the images that have each file, and `images/<image>.packages.json`, the list that the files of each image were downloaded from. |
| `franca-<image>-<version>-gpl-source.manifest.tsv` | The files of one image: the archive that each file is in, and its package, version, licence, size, SHA-256, what it was checked against, and the address it was downloaded from. |

The images that share a base image have mostly the same packages, so their files are in one archive. Each image's manifest lists what is in that image.

For a Debian package, the folder is `debian/<source package>_<version>/`. It has the `.dsc` file and the archives named in it, which are the files that `apt-get source` downloads. For an Alpine package, the folder is `alpine/<origin>-<version>/`. It has the folder of the origin in the aports repository (the `APKBUILD`, the patches, and the install and trigger scripts), and the source archives that the `APKBUILD` names.

Each image has the file `/usr/share/licenses/franca/SOURCE.txt` with the address of its release page, `https://github.com/Franca-Language-Learning/Franca/releases/tag/<version>`. Releases and their attachments are kept as long as their images can be pulled from ghcr.io.

The archives and manifests have build provenance, made by the release workflow. With the GitHub CLI, in the folder where the files were downloaded:

```sh
gh attestation verify franca-v0.1.0-gpl-source-debian-13.tar \
  --repo Franca-Language-Learning/Franca \
  --signer-workflow Franca-Language-Learning/Franca/.github/workflows/release.yml
```

### How the source is found

In the release workflow, `tools/gpl-source-bundle.sh` is run in the `images` job for each image, after the image is built and scanned and before it is pushed to ghcr.io. If the step fails, the image is not pushed and the release is not published. `tools/pack_gpl_sources.py` then makes the attachments in the `release` job.

1. The packages are read from the image's SBOM by `tools/list_gpl_packages.py`. A Debian or Alpine package is listed when its licence names the GPL, LGPL or AGPL, in any version, with or without an exception, and also in a combined licence such as `MIT AND GPL-2.0-only` or `BSD-3-Clause OR GPL-2.0-only`. Syft gives a Debian package every licence in its copyright file, so a package is also listed when a small part of it is under the GPL (openssl is an example). The packages are grouped by source package, with the source version. The OS source packages that are not listed are printed in the job's log with their licences.
2. The image's package database (`/var/lib/dpkg/status` or `/lib/apk/db/installed`) is compared with the SBOM. When an installed source package is missing from the SBOM, the step fails.
3. When Syft cannot match a Debian copyright file to licence identifiers, the SBOM names the file by its SHA-256 and leaves its text out. Such a package, and a package with no licence at all, needs a licence in `tools/gpl_licence_reviewed.txt`, read from the copyright file by a person. Each one without it is shown as a warning on the run's summary page, and the step fails. A changed copyright file has another SHA-256, so it needs a new review. gcc-14 (the GCC runtime libraries) and libxcrypt are in that list.
4. The source is downloaded by `tools/fetch_gpl_sources.py`. Debian source packages are downloaded from deb.debian.org, or from snapshot.debian.org when the version is no longer on deb.debian.org. For Alpine, the aports folder is downloaded from gitlab.alpinelinux.org at the commit that the package was built from, which is recorded in the image's package database. The source archives are downloaded from distfiles.alpinelinux.org. When an archive is not on distfiles.alpinelinux.org, it is downloaded from the address in the `APKBUILD`.
5. The files are checked against the checksums in the `.dsc` file or the `APKBUILD`. The `.dsc` file and the `APKBUILD` are taken as they are from deb.debian.org and gitlab.alpinelinux.org over HTTPS, and checked against the source version or the pkgver and pkgrel in the image. The files from snapshot.debian.org are also checked against their SHA-1. The install and trigger scripts in an aports folder have no checksum in the `APKBUILD` and are checked by the commit only. When the exact source of a package cannot be found, there is an error that names the package. A file of another version is not used in its place.

The same scripts are run in the *Container bundle* job on the images built there, once a week and on pull requests that change these scripts or the workflows. Nothing is attached. A package whose source cannot be found is then seen before a release. Pull requests that update the images are not held up by this step, because the servers with the source are sometimes slow or refuse downloads for a while.

## What else is checked in the release workflow

- The image is scanned with Grype before it is pushed, and it is not pushed if there is a known vulnerability of high or critical severity that has a fix.
- The SBOM is made with Syft and is attached to the GitHub release as well.
- The same scan runs on every pull request, in the *Container bundle* job.
