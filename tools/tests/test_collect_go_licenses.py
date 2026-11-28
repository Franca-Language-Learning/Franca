"""Tests for tools/collect-go-licenses.sh, which copies the licence files of the Go modules in a program into a folder.

The script reads the module list with `go version -m` and the folders with `go env`, and downloads a module that is
not in the module cache with `go mod download`. Here `go` is a stand-in script that answers those three commands from
files in a temporary folder, so the tests need no Go toolchain and no network.
"""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "collect-go-licenses.sh"

STAND_IN_GO = r"""#!/bin/sh
# A stand-in for the go command, for the tests of collect-go-licenses.sh.
case "$1 $2" in
    "version -m") cat "$FAKE_GO/buildinfo.txt" ;;
    "env GOMODCACHE") echo "$FAKE_GO/modcache" ;;
    "env GOROOT") echo "$FAKE_GO/goroot" ;;
    "mod download")
        # The module is copied from the stand-in for the module proxy, at the path go would use in the cache.
        echo "$3" >> "$FAKE_GO/downloads.txt"
        escaped="$(printf '%s' "$3" | sed 's/D/!d/g')"
        mkdir -p "$FAKE_GO/modcache/$(dirname "$escaped")"
        cp -R "$FAKE_GO/proxy/$3" "$FAKE_GO/modcache/$escaped"
        ;;
    *) echo "unexpected: go $*" >&2; exit 2 ;;
esac
"""

BUILD_INFO = (
    "/out/program: go1.27.4\n"
    "\tpath\texample.com/program/cmd/program\n"
    "\tmod\texample.com/program\t(devel)\t\n"
    "\tdep\tgithub.com/BurntSushi/toml\tv1.4.0\th1:aaa=\n"
    "\tdep\tgithub.com/klauspost/compress\tv1.20.0\th1:bbb=\n"
    "\t=>\tgithub.com/klauspost/compress\tv1.20.2\th1:ccc=\n"
    "\tdep\tgolang.org/x/net\tv0.62.0\th1:ddd=\n"
    "\tdep\texample.com/Downloaded\tv1.0.0\th1:eee=\n"
    "\tbuild\t-trimpath=true\n"
)


def write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)


@pytest.fixture
def fake_go(tmp_path: Path) -> Path:
    root = tmp_path / "fake-go"
    bin_folder = root / "bin"
    bin_folder.mkdir(parents=True)
    go = bin_folder / "go"
    go.write_text(STAND_IN_GO)
    go.chmod(0o755)
    write(root / "buildinfo.txt", BUILD_INFO)
    write(root / "goroot" / "LICENSE", "Copyright 2009 The Go Authors.\n")
    write(root / "goroot" / "PATENTS", "Additional IP Rights Grant (Patents)\n")
    cache = root / "modcache"
    write(cache / "github.com" / "!burnt!sushi" / "toml@v1.4.0" / "COPYING", "toml licence\n")
    write(cache / "github.com" / "!burnt!sushi" / "toml@v1.4.0" / "decode.go", "package toml\n")
    write(cache / "github.com" / "klauspost" / "compress@v1.20.2" / "LICENSE", "compress licence\n")
    write(cache / "golang.org" / "x" / "net@v0.62.0" / "LICENSE", "net licence\n")
    write(cache / "golang.org" / "x" / "net@v0.62.0" / "PATENTS", "net patents\n")
    write(root / "proxy" / "example.com" / "Downloaded@v1.0.0" / "LICENSE.md", "downloaded licence\n")
    write(root / "source" / "LICENSE", "program licence\n")
    return root


def run(fake_go: Path, out: Path, main: str, statements: Path | None = None) -> subprocess.CompletedProcess[str]:
    env = {"PATH": f"{fake_go / 'bin'}:/usr/bin:/bin", "FAKE_GO": str(fake_go), "HOME": str(fake_go)}
    env["GO_LICENCE_STATEMENTS"] = str(statements or fake_go / "no-statements.txt")
    return subprocess.run(["sh", str(SCRIPT), str(out), "/out/program", main], capture_output=True, text=True, env=env, check=False)


def test_the_licence_files_of_the_modules_are_copied(fake_go: Path, tmp_path: Path) -> None:
    out = tmp_path / "out"

    result = run(fake_go, out, str(fake_go / "source"))

    assert result.returncode == 0, result.stdout + result.stderr
    assert (out / "github.com" / "BurntSushi" / "toml@v1.4.0" / "COPYING").read_text() == "toml licence\n"
    assert not (out / "github.com" / "BurntSushi" / "toml@v1.4.0" / "decode.go").exists()
    assert sorted(p.name for p in (out / "golang.org" / "x" / "net@v0.62.0").iterdir()) == ["LICENSE", "PATENTS"]


def test_a_replaced_module_is_taken_from_its_replacement(fake_go: Path, tmp_path: Path) -> None:
    out = tmp_path / "out"

    run(fake_go, out, str(fake_go / "source"))

    assert (out / "github.com" / "klauspost" / "compress@v1.20.2" / "LICENSE").is_file()
    assert not (out / "github.com" / "klauspost" / "compress@v1.20.0").exists()


def test_a_module_that_is_not_in_the_cache_is_downloaded(fake_go: Path, tmp_path: Path) -> None:
    out = tmp_path / "out"

    run(fake_go, out, str(fake_go / "source"))

    assert (fake_go / "downloads.txt").read_text() == "example.com/Downloaded@v1.0.0\n"
    assert (out / "example.com" / "Downloaded@v1.0.0" / "LICENSE.md").read_text() == "downloaded licence\n"


def test_the_go_standard_library_and_the_main_module_are_included(fake_go: Path, tmp_path: Path) -> None:
    out = tmp_path / "out"

    run(fake_go, out, str(fake_go / "source"))

    assert sorted(p.name for p in (out / "go@1.27.4").iterdir()) == ["LICENSE", "PATENTS"]
    assert (out / "example.com" / "program@source" / "LICENSE").read_text() == "program licence\n"


def test_the_main_module_can_be_left_out(fake_go: Path, tmp_path: Path) -> None:
    out = tmp_path / "out"

    result = run(fake_go, out, "-")

    assert result.returncode == 0, result.stdout + result.stderr
    assert not (out / "example.com" / "program@source").exists()


def test_the_module_list_is_written(fake_go: Path, tmp_path: Path) -> None:
    out = tmp_path / "out"

    run(fake_go, out, str(fake_go / "source"))

    assert (out / "modules.txt").read_text().splitlines() == [
        "go 1.27.4",
        "example.com/program source",
        "github.com/BurntSushi/toml v1.4.0",
        "github.com/klauspost/compress v1.20.2",
        "golang.org/x/net v0.62.0",
        "example.com/Downloaded v1.0.0",
    ]


def test_a_module_without_a_licence_file_fails_the_script(fake_go: Path, tmp_path: Path) -> None:
    os.remove(fake_go / "modcache" / "golang.org" / "x" / "net@v0.62.0" / "LICENSE")
    os.remove(fake_go / "modcache" / "golang.org" / "x" / "net@v0.62.0" / "PATENTS")

    result = run(fake_go, tmp_path / "out", str(fake_go / "source"))

    assert result.returncode == 1
    assert "golang.org/x/net v0.62.0" in result.stderr


@pytest.mark.parametrize(
    "source_file", ["license.go", "notice_test.go", "LICENSE.json", "license.rs", "notice.sh", "license.ts", "license.proto"]
)
def test_a_source_file_named_like_a_licence_is_not_counted_as_a_licence_file(fake_go: Path, tmp_path: Path, source_file: str) -> None:
    net = fake_go / "modcache" / "golang.org" / "x" / "net@v0.62.0"
    os.remove(net / "LICENSE")
    os.remove(net / "PATENTS")
    write(net / source_file, "package net\n")

    result = run(fake_go, tmp_path / "out", str(fake_go / "source"))

    assert result.returncode == 1
    assert "golang.org/x/net v0.62.0" in result.stderr
    assert not (tmp_path / "out" / "golang.org" / "x" / "net@v0.62.0" / source_file).exists()


def test_a_source_file_named_like_a_licence_is_not_copied_next_to_the_licence(fake_go: Path, tmp_path: Path) -> None:
    write(fake_go / "source" / "license.go", "package program\n")
    out = tmp_path / "out"

    result = run(fake_go, out, str(fake_go / "source"))

    assert result.returncode == 0, result.stdout + result.stderr
    assert sorted(p.name for p in (out / "example.com" / "program@source").iterdir()) == ["LICENSE"]


def test_a_module_listed_with_a_licence_statement_gets_that_file(fake_go: Path, tmp_path: Path) -> None:
    net = fake_go / "modcache" / "golang.org" / "x" / "net@v0.62.0"
    os.remove(net / "LICENSE")
    os.remove(net / "PATENTS")
    write(net / "README.md", "## License\nBSD-3-Clause\n")
    statements = tmp_path / "statements.txt"
    statements.write_text("# module version and file\ngolang.org/x/net@v0.62.0 README.md\n")

    result = run(fake_go, tmp_path / "out", str(fake_go / "source"), statements=statements)

    assert result.returncode == 0, result.stdout + result.stderr
    copied = tmp_path / "out" / "golang.org" / "x" / "net@v0.62.0" / "README.md"
    assert copied.read_text() == "## License\nBSD-3-Clause\n"


def test_a_licence_statement_for_another_version_of_the_module_is_not_used(fake_go: Path, tmp_path: Path) -> None:
    net = fake_go / "modcache" / "golang.org" / "x" / "net@v0.62.0"
    os.remove(net / "LICENSE")
    os.remove(net / "PATENTS")
    write(net / "README.md", "## License\nBSD-3-Clause\n")
    statements = tmp_path / "statements.txt"
    statements.write_text("golang.org/x/net@v0.61.0 README.md\ngolang.org/x/net README.md\n")

    result = run(fake_go, tmp_path / "out", str(fake_go / "source"), statements=statements)

    assert result.returncode == 1
    assert "golang.org/x/net v0.62.0" in result.stderr


# A program built in GOPATH mode, as Docker builds its docker command: the build information has no mod and no dep lines.
GOPATH_BUILD_INFO = "/out/program: go1.27.4\n\tpath\tgithub.com/docker/cli/cmd/docker\n\tbuild\t-compiler=gc\n\tbuild\tCGO_ENABLED=0\n"


@pytest.mark.parametrize("main", ["the source folder", "-"])
def test_a_program_without_module_information_fails_the_script(fake_go: Path, tmp_path: Path, main: str) -> None:
    write(fake_go / "buildinfo.txt", GOPATH_BUILD_INFO)

    result = run(fake_go, tmp_path / "out", "-" if main == "-" else str(fake_go / "source"))

    assert result.returncode == 1
    assert "/out/program has no module information, so its modules cannot be read" in result.stderr
