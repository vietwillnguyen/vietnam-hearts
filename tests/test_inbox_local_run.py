"""The inbox/ directory's local-run tooling: the ``inbox/ic`` wrapper and the
key file template.

``inbox/ic`` replaced a shell alias, which only expands in an interactive
shell: in a script, an agent's shell or CI the README's commands failed with
``ic: command not found``. These tests run the wrapper with a stand-in ``uv``
so they need no network and install nothing.
"""

from __future__ import annotations

import os
import re
import shutil
import stat
import subprocess
from pathlib import Path

import pytest

INBOX = Path(__file__).resolve().parent.parent / "inbox"
IC = INBOX / "ic"
ENV_EXAMPLE = INBOX / ".env.example"
BASH = shutil.which("bash")

pytestmark = pytest.mark.skipif(BASH is None, reason="needs bash")


def _run_ic(tmp_path: Path, path_dirs: list[Path], *args: str):
    return subprocess.run(
        [BASH, str(IC), *args],
        cwd=tmp_path,
        env={"PATH": os.pathsep.join(str(d) for d in path_dirs)},
        capture_output=True,
        text=True,
        timeout=30,
    )


def test_ic_is_executable():
    assert IC.stat().st_mode & stat.S_IXUSR


def test_ic_runs_uv_with_the_pinned_requirements_from_any_directory(tmp_path):
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    fake_uv = bin_dir / "uv"
    fake_uv.write_text('#!/bin/sh\nfor a in "$@"; do echo "$a"; done\n')
    fake_uv.chmod(0o755)

    result = _run_ic(
        tmp_path, [bin_dir, Path("/usr/bin"), Path("/bin")], "python", "-c", "pass"
    )

    assert result.returncode == 0, result.stderr
    assert result.stdout.splitlines() == [
        "run",
        "--no-project",
        "--python",
        "3.12",
        "--with-requirements",
        str(INBOX / "requirements.txt"),
        "python",
        "-c",
        "pass",
    ]


def test_ic_says_how_to_install_uv_when_it_is_missing(tmp_path):
    empty = tmp_path / "empty"
    empty.mkdir()

    result = _run_ic(tmp_path, [empty], "python", "-c", "pass")

    assert result.returncode == 127
    assert "uv" in result.stderr
    assert "https://docs.astral.sh/uv/" in result.stderr


def test_env_example_names_the_keys_and_holds_no_value():
    assignments = [
        line
        for line in ENV_EXAMPLE.read_text(encoding="utf-8").splitlines()
        if line.strip() and not line.lstrip().startswith("#")
    ]

    names = [line.split("=", 1)[0] for line in assignments]
    assert "OPENROUTER_API_KEY" in names
    for line in assignments:
        assert re.fullmatch(r"[A-Z][A-Z0-9_]*=", line), (
            f"{line.split('=', 1)[0]} must be left empty in the template"
        )
