Licences of the software in this image

This image is part of Franca, a web app for learning languages as an adult. The Franca
authors built and published it from the public repository
https://github.com/Franca-Language-Learning/Franca. The source code of a release is the
Git tag with the release's version, for example v0.1.0. The image's tag has the same
version.


Files in this folder

LICENSE     The Apache License 2.0, under which Franca's own code is licensed.

NOTICE      Franca's attribution notices.

README.txt  This file.

SOURCE.txt  The address of the Franca release page with the source of the GPL and LGPL
            packages in this image.

python/     In the app image: the licence files of the Python packages in /app/.venv,
            in a folder for each package. packages.txt lists the packages with their
            licences. Some packages contain compiled libraries from other projects,
            such as OpenSSL and Rust libraries in cryptography. Their folder has the
            package's SBOM in sboms/, which lists those libraries with their licence
            names. The packages do not include the licence texts of those libraries.

client/     In the caddy image: THIRD-PARTY-LICENSES.txt, with the licences of the
            JavaScript packages in the web client. The same file is served by the web
            server at /THIRD-PARTY-LICENSES.txt.

alpine/     In the caddy, status and tailscale images: packages.txt lists the Alpine
            packages in the image with their licence names. Alpine publishes licence
            files for few of its packages, mostly in -doc packages, which are not
            installed in the image. None of the packages in this image has licence
            files at present. If a package with licence files is added, its files
            are in another folder in alpine/.

Other       The licence files of the Go modules in a program that was built for the
folders     image (caddy, restic, gatus, tailscale, docker, docker-compose, cosign).
            modules.txt in the program's folder lists the modules, and go@<version>
            has the licence of the Go standard library.


Software from the base image

The app, backup and updater images are based on Debian, and the caddy, status and
tailscale images on Alpine Linux. The notices of the base image's software are where the
base image has them:

- Debian packages have their copyright and licence in /usr/share/doc/<package>/copyright,
  and their versions in /var/lib/dpkg/status.
- Python, in the Debian-based images, has its licence in
  /usr/local/lib/python3.14/LICENSE.txt.
- Python packages that came with the base image, such as pip, have their licence files
  in /usr/local/lib/python3.14/site-packages/<package>.dist-info/.
- Alpine packages have their names, versions and licence names in /lib/apk/db/installed,
  and in alpine/packages.txt in this folder.

Some of these packages are licensed under the GNU General Public License or the GNU
Lesser General Public License, such as bash in Debian and BusyBox in Alpine. Their source
code, at the versions in this image, is attached to the Franca release with the same
version as this image's tag. SOURCE.txt has the address of that release page. There,
the files franca-<version>-gpl-source-<distribution>-<release>.tar have the source, and
franca-<image>-<version>-gpl-source.manifest.tsv lists the files of this image, with
their licences, their SHA-256 checksums and the archive that each one is in.
