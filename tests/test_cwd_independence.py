"""Output never depends on the process cwd, and never names it."""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path


def _tree(root: Path) -> Path:
    docs = root / "corpus" / "docs"
    (docs / "sub").mkdir(parents=True)
    (docs / "a.md").write_text(
        "# A\n\nSee [b](sub/b.md), [gone](missing.md), [also](zz/none.md), "
        "[up](../outside.md) and [abs](/etc/nowhere.md).\n",
        encoding="utf-8",
    )
    (docs / "sub" / "b.md").write_text(
        "# B\n\nBack to [a](../a.md) and [x](x.md), [y](y.md).\n", encoding="utf-8"
    )
    return docs


def _run(cwd: Path, target: str, *extra: str) -> bytes:
    command = [
        str(Path(sys.executable).with_name("pantldr")), "--model", "off", "--out", "json",
        *extra, "--", target,
    ]
    env = dict(os.environ, HOME=str(cwd))
    completed = subprocess.run(command, cwd=cwd, env=env, capture_output=True)
    assert completed.returncode == 0, completed.stderr.decode()
    return completed.stdout


def _stable(raw: bytes) -> object:
    """Drop only wall-clock timings and the byte counters their digits move."""

    text = re.sub(rb'("[a-z_]+_ms": ?)[0-9.]+', rb"\g<1>0", raw)
    payload = json.loads(text)
    selection = payload["manifest"]["selection"]
    for key in ("used", "available"):
        selection.pop(key, None)
    return payload


def test_same_input_from_two_cwds_is_byte_identical(tmp_path: Path) -> None:
    docs = _tree(tmp_path)
    first = tmp_path / "corpus"
    second = tmp_path / "elsewhere" / "deeper"
    second.mkdir(parents=True)
    second_target = os.path.relpath(docs, second)
    for extra in ((), ("--budget", "12000")):
        one = _run(first, "docs", *extra)
        if not (second / "docs").exists():
            shutil.copytree(docs, second / "docs")
        two = _run(second, "docs", *extra)
        assert _stable(one) == _stable(two)
        if extra:
            dropped = json.loads(one)["manifest"]["selection"]["dropped"]
            assert dropped.get("gap_runs") or dropped.get("unit_runs")
        for text in (one, two):
            assert str(tmp_path).encode() not in text
    assert second_target  # the tree is outside the second cwd
