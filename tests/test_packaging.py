"""Every manifest names the version this checkout builds."""

import json
import re
from pathlib import Path

from pantldr import __version__

ROOT = Path(__file__).resolve().parents[1]


def _read(path: str) -> dict:
    return json.loads((ROOT / path).read_text(encoding="utf-8"))


def test_manifests_pin_this_version():
    server = _read("server.json")
    assert server["version"] == __version__
    assert server["packages"][0]["version"] == __version__
    assert _read("pancode/plugin.json")["version"] == __version__
    assert _read(".codex-plugin/plugin.json")["version"] == __version__
    for path in ("pancode/mcp.json", "pancode/.mcp.json"):
        args = _read(path)["mcpServers"]["pantldr"]["args"]
        assert args[:3] == ["--from", f"pantldr=={__version__}", "pantldr-mcp"]


def test_readme_works_on_pypi():
    text = (ROOT / "README.md").read_text(encoding="utf-8")
    assert f"<!-- mcp-name: {_read('server.json')['name']} -->" in text
    targets = re.findall(r"\]\(([^)\s]+)|<img[^>]*src=\"([^\"]+)", text)
    links = [markdown or image for markdown, image in targets]
    assert [link for link in links if not link.startswith(("https://", "#"))] == []
