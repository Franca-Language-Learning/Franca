"""A rehearsal of the security updates of the Franca system (story E01-018). Run from the repository root:
    python3 infra/tests/rehearse_system_updates.py

It needs Docker and the internet (deb.debian.org and download.docker.com). It runs in a Debian 13 container, as the
Franca system is Debian 13:
1. unattended-upgrades is installed with the settings that the installer writes, and Docker's package source is added
   with its signing key, checked by fingerprint as the installer does;
2. an older docker-ce-cli is installed;
3. unattended-upgrade --dry-run has to list docker-ce-cli among the packages it would upgrade, which shows that the
   origin and label in the settings match Docker's package source. Its list of allowed origins has to be Franca's list
   and not Debian's own.
"""

import sys
import tempfile
from pathlib import Path

from rehearsal import ROOT, Checks, sh

sys.path[:0] = [str(ROOT / "installer" / "linux"), str(ROOT / "infra" / "updater")]

import franca_install as fi  # noqa: E402

# The same Debian 13 image as the base of Franca's images.
DEBIAN = "python:3.14.10-slim-trixie@sha256:22eafb370920ad8b429e0aec3fff433e0669968519f5d60469d83729c138b28b"  # renovate: image

SCRIPT = r"""
set -eu
export DEBIAN_FRONTEND=noninteractive
apt-get update -qq
apt-get install -y -qq --no-install-recommends ca-certificates curl gnupg unattended-upgrades > /dev/null
install -m 0755 -d /etc/apt/keyrings
curl -fsSL "$DOCKER_KEY_URL" -o /etc/apt/keyrings/docker.asc
gpg --show-keys --with-colons /etc/apt/keyrings/docker.asc | grep -q "^fpr:::::::::$DOCKER_KEY_FINGERPRINT:"
. /etc/os-release
echo "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.asc] https://download.docker.com/linux/debian $VERSION_CODENAME stable" \
    > /etc/apt/sources.list.d/docker.list
apt-get update -qq
older="$(apt-cache madison docker-ce-cli | awk 'NR == 2 {print $3}')"
echo "The older docker-ce-cli: $older"
apt-get install -y -qq --no-install-recommends "docker-ce-cli=$older" > /dev/null
unattended-upgrade --dry-run --debug 2>&1
"""

# The origins in fi.UNATTENDED_UPGRADES_SETTINGS, as unattended-upgrade writes them for Debian 13 (trixie).
ALLOWED = (
    "origin=Debian,codename=trixie-security,label=Debian-Security",
    "origin=Debian,codename=trixie,label=Debian",
    "origin=Docker,label=Docker CE",
)


def logged(output: str, label: str) -> str:
    """The text after the label on the first line of the output that has it, or an empty string. The line may start
    with a time and a level, depending on the version of unattended-upgrades."""
    return next((line.split(label, 1)[1].strip() for line in output.splitlines() if label in line), "")


def main() -> int:
    checks = Checks()
    with tempfile.TemporaryDirectory() as folder:
        settings = Path(folder) / "52franca-unattended-upgrades"
        settings.write_text(fi.UNATTENDED_UPGRADES_SETTINGS, encoding="utf-8")
        settings.chmod(0o644)
        ran = sh(
            "docker", "run", "--rm", "-i",
            "-e", f"DOCKER_KEY_URL={fi.DOCKER_KEY_URL}", "-e", f"DOCKER_KEY_FINGERPRINT={fi.DOCKER_KEY_FINGERPRINT}",
            "-v", f"{settings}:{fi.UNATTENDED_UPGRADES_CONFIG}:ro",
            DEBIAN, "sh", "-s",
            stdin=SCRIPT, check=False,
        )  # fmt: skip
    output = ran.stdout + ran.stderr
    checks.check(ran.returncode == 0, "unattended-upgrades and Docker's package source are set up as the installer does")
    allowed = logged(output, "Allowed origins are:")
    checks.check(
        all(origin in allowed for origin in ALLOWED) and allowed.count("origin=") == len(ALLOWED),
        f"the allowed origins are Franca's list ({allowed or 'not listed'})",
    )
    upgraded = logged(output, "Packages that will be upgraded:")
    checks.check("docker-ce-cli" in upgraded.split(), f"the older docker-ce-cli would be upgraded ({upgraded or 'nothing listed'})")
    if checks.failures:
        print(output[-6000:])
    return checks.exit_code()


if __name__ == "__main__":
    sys.exit(main())
