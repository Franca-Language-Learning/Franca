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

The images are built on Debian and Alpine Linux base images. Some of the packages in them are licensed under the GNU GPL or LGPL, for example glibc in Debian and BusyBox in Alpine. Whoever passes on these programs has to make their source code available. The product owner decided on 28 November 2026 that this source is published with each release, so that no written offer of the source is needed.

These files are attached to each release on GitHub, for each of the six images:

| File | What is in it |
|---|---|
| `franca-<image>-<version>-gpl-source.tar` | A folder for each source package under the GPL, LGPL or AGPL, with its source at the version in the image. There is also `MANIFEST.tsv` and `packages.json`, the list that the files were downloaded from. |
| `franca-<image>-<version>-gpl-source.manifest.tsv` | The same `MANIFEST.tsv`: each file with its package, version, licence, size, SHA-256 and the address it was downloaded from. |

For a Debian package, the folder is `debian/<source package>_<version>/`. It has the `.dsc` file and the archives named in it, which are the files that `apt-get source` downloads. For an Alpine package, the folder is `alpine/<origin>-<version>/`. It has the `APKBUILD` from the aports repository, the patches and other files next to it, and the source archives that the `APKBUILD` names.

### How the source is found

In the release workflow, `tools/gpl-source-bundle.sh` is run for each image in the `gpl-source` job, after the images are built.

1. The packages are read from the image's SBOM by `tools/list_gpl_packages.py`. A Debian or Alpine package is listed when its licence names the GPL, LGPL or AGPL, in any version and also in a combined licence such as `MIT AND GPL-2.0-only`. The packages are grouped by source package, with the source version that is recorded in the image's package database.
2. The source is downloaded by `tools/fetch_gpl_sources.py`. Debian source packages are downloaded from deb.debian.org, or from snapshot.debian.org when the version is no longer on deb.debian.org. For Alpine, the `APKBUILD` of the same version is looked up in the history of the Alpine branch in aports, for example `3.23-stable`, and the source archives are downloaded from distfiles.alpinelinux.org.
3. The files are checked against the checksums in the `.dsc` file or the `APKBUILD`. When the exact source of a package cannot be found, there is an error that names the package, and the release is not published. A file of another version is not used in its place.

Packages with no licence in the SBOM are listed in the job's log, to be checked by hand. They are not in the archive.

The same script is run in the *Container bundle* job on the images built there, once a week and on pull requests that change these scripts or the release workflow. Nothing is attached. A package whose source cannot be found is then seen before a release. Pull requests that update the images are not held up by this step, because the servers with the source are sometimes slow or refuse downloads for a while.

## What else is checked in the release workflow

- The image is scanned with Grype, and it is not signed if there is a known vulnerability of high or critical severity that has a fix.
- The SBOM is made with Syft and is attached to the GitHub release as well.
- The same scan runs on every pull request, in the *Container bundle* job.
