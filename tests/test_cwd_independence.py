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


def _run(cwd: Path, target: str, *extra: str, code: int = 0) -> subprocess.CompletedProcess[bytes]:
    command = [
        str(Path(sys.executable).with_name("pantldr")), "--model", "off", *extra, "--", target,
    ]
    env = dict(os.environ, HOME=str(cwd))
    completed = subprocess.run(command, cwd=cwd, env=env, capture_output=True)
    assert completed.returncode == code, completed.stderr.decode()
    return completed


def _unbudgeted_stable(raw: bytes) -> object:
    """Unbudgeted output keeps wall-clock timings (D-071); zero them here."""

    text = re.sub(rb'("[a-z_]+_ms": ?)[0-9.]+', rb"\g<1>0", raw)
    payload = json.loads(text)
    payload["manifest"]["selection"].pop("used", None)
    payload["manifest"]["selection"].pop("available", None)
    return payload


def test_same_input_from_two_cwds_is_byte_identical(tmp_path: Path) -> None:
    docs = _tree(tmp_path)
    first = tmp_path / "corpus"
    second = tmp_path / "elsewhere" / "deeper"
    second.mkdir(parents=True)
    shutil.copytree(docs, second / "docs")
    for out in ("json", "md"):
        one = _run(first, "docs", "--out", out, "--budget", "12000").stdout
        two = _run(second, "docs", "--out", out, "--budget", "12000").stdout
        assert one == two
        assert b"_ms" not in one
        assert str(tmp_path).encode() not in one
    dropped = json.loads(
        _run(first, "docs", "--out", "json", "--budget", "12000").stdout
    )["manifest"]["selection"]["dropped"]
    assert dropped.get("gap_runs") or dropped.get("unit_runs")
    one = _run(first, "docs", "--out", "json").stdout
    two = _run(second, "docs", "--out", "json").stdout
    assert _unbudgeted_stable(one) == _unbudgeted_stable(two)
    for text in (one, two):
        assert str(tmp_path).encode() not in text


def test_retry_at_reported_minimum_succeeds(tmp_path: Path) -> None:
    docs = _tree(tmp_path)
    for out in ("json", "md", "ansi", "html"):
        refused = _run(docs.parent, "docs", "--out", out, "--budget", "100", code=5)
        minimum = re.search(rb"needs (\d+) bytes", refused.stderr)
        assert minimum, refused.stderr.decode()
        for _attempt in range(3):
            _run(docs.parent, "docs", "--out", out, "--budget", minimum.group(1).decode())
        _run(
            docs.parent, "docs", "--out", out,
            "--budget", str(int(minimum.group(1)) - 1), code=5,
        )
