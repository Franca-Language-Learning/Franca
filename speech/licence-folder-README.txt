Licences of the software in this image

This image is the test image of Franca's speech container (story E09-011). The Franca
authors built it from the public repository
https://github.com/Franca-Language-Learning/Franca. It is not published. Franca's speech
code is licensed under the GNU General Public License version 3 or later, because the
image has espeak-ng (in piper-tts), which is licensed under the GPL version 3 or later.


Files in this folder

LICENSE      The GNU General Public License version 3, under which Franca's speech code is
             licensed (version 3 or, at your option, any later version).

NOTICE       Franca's attribution notices.

README.txt   This file.

SOURCE.txt   Where to get the source of Franca's speech code and of the GPL, LGPL and other
             programs in this image, at the versions in this image.

python/      The licence files of the Python packages in /app/.venv, in a folder for each
             package. packages.txt lists the packages with their licences. sherpa-onnx-core
             has no licence file in its wheel, so it has the files of sherpa-onnx, which is
             built from the same source. onnxruntime has its LICENSE and
             ThirdPartyNotices.txt in its package folder, and flatbuffers has none, so the
             Apache License 2.0 from Debian is used for it. The GPL text of piper-tts, which
             also covers espeak-ng, is in python/piper-tts-<version>/COPYING.

alsa-lib-LGPL-2.1.txt
             The GNU Lesser General Public License version 2.1, for alsa-lib, which is
             bundled in the sherpa-onnx wheel.


Software from the base image

The image is based on Debian. Debian packages have their copyright and licence in
/usr/share/doc/<package>/copyright, and their versions in /var/lib/dpkg/status. Python has
its licence in /usr/local/lib/python3.14/LICENSE.txt. Some Debian packages are licensed
under the GNU GPL or LGPL, such as bash. Their source is on https://deb.debian.org and
https://snapshot.debian.org at the versions in this image.


Models

The models are not in this image. They are downloaded separately, pinned by their SHA-256,
and their licences are listed in speech/models.txt in the repository.
