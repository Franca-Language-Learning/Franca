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
- In the Alpine images, the installed packages are listed with their licence names in `alpine/packages.txt` by `tools/collect-alpine-licenses.sh`. Licence files in `/usr/share/licenses/` are copied too, but none of the packages in these images has any. Most Alpine packages are published without licence files, or with them in a `-doc` package. In an earlier version of this step, the `-doc` packages were installed for a moment in each build, and no licence files were found in them. That part was removed, and the list was kept.

The Dockerfiles are checked for these steps by `infra/tests/test_image_licenses.py`. The test fails if a file is copied into a final stage from another image or downloaded there, or if a program is copied from a build stage without a licence step for that program. The folder in the built images is checked by `infra/tests/test-bundle.sh` in the *Container bundle* job, and its files are listed in the job's log.

### Software from the base images

The app, backup and updater images are based on Debian, and the other three on Alpine Linux. Debian packages already have their copyright files in `/usr/share/doc/<package>/copyright`, so they are left as they are. Python packages that came with the Debian-based Python image, such as pip, have their licence files in `/usr/local/lib/python3.14/site-packages/<package>.dist-info/`. Alpine packages have their licence names in `/lib/apk/db/installed`, and they are listed in `alpine/packages.txt` in the licence folder. None of the Alpine packages in these images has licence files at present.

Some base-image packages are under the GNU GPL, such as bash in Debian and BusyBox in Alpine. The README in the licence folder has the addresses of their source code: the Debian snapshot archive (snapshot.debian.org), and for Alpine the aports repository for the build files and patches and distfiles.alpinelinux.org for the source archives. None of Franca's own code in the published images is under the GPL. The `speech/` folder is GPL-3.0-or-later, but the speech container is built in a later story and is not in these images. When it is published, its image needs an offer of the source code of Franca's speech code, for example the release tag, and of the GPL programs in the image, such as espeak-ng.

## What else is checked in the release workflow

- The image is scanned with Grype, and it is not signed if there is a known vulnerability of high or critical severity that has a fix.
- The SBOM is made with Syft and is attached to the GitHub release as well.
- The same scan runs on every pull request, in the *Container bundle* job.
