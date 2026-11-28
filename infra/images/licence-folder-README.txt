Licences of the software in this image

This image is part of Franca, a web app for learning languages as an adult. The Franca
authors built and published it from the public repository
https://github.com/Franca-Language-Learning/Franca. The source code of a release is the
Git tag with the release's version, for example v0.1.0. The image's tag has the same
version.


Files in this folder

LICENSE     The Apache License 2.0, under which Franca's own code is licensed.

NOTICE      Franca's attribution notices.

python/     In the app image: the licence files of the Python packages in /app/.venv,
            in a folder for each package. packages.txt lists the packages with their
            licences.

client/     In the caddy image: THIRD-PARTY-LICENSES.txt, with the licences of the
            JavaScript packages in the web client. The same file is served by the web
            server at /THIRD-PARTY-LICENSES.txt.

Other       In the other images: the licence files of the Go modules in a program that
folders     was built for the image (caddy, restic, gatus, tailscale, docker-compose,
            cosign) or copied into it (docker). modules.txt in the program's folder
            lists the modules, and go@<version> has the licence of the Go standard
            library.


Software from the base image

The app, backup and updater images are based on Debian, and the caddy, status and
tailscale images on Alpine Linux. The notices of the base image's software are where the
base image has them:

- Debian packages have their copyright and licence in /usr/share/doc/<package>/copyright,
  and their versions in /var/lib/dpkg/status.
- Python, in the Debian-based images, has its licence in
  /usr/local/lib/python3.14/LICENSE.txt.
- Alpine packages have their names, versions and licence names in /lib/apk/db/installed.

Some of these packages are licensed under the GNU General Public License, for example
bash and coreutils in Debian and BusyBox in Alpine. Their source code, for the package
versions listed in the files above, is at https://snapshot.debian.org/ and
https://gitlab.alpinelinux.org/alpine/aports.
