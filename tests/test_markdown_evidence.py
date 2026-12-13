"""Long-Markdown evidence quality (D-062, D-063)."""

from __future__ import annotations

import pantldr
from pantldr.extract.text import extract
from pantldr.render import _ranked_unit_indexes
from pantldr.unit import Modality


def _doc(tmp_path):
    (tmp_path / "b.md").write_text("# B\n\nThe target document body.\n", encoding="utf-8")
    a = tmp_path / "a.md"
    a.write_text(
        "# Guide\n\n## Terms\n\n"
        "A run is one attempt; see [B](b.md) and [B again](b.md) and [ext](https://example.org/x).\n\n"
        "## More\n\n### Deep\n\nSecond paragraph of real substance.\n",
        encoding="utf-8",
    )
    return a


def test_links_ride_on_their_grounded_host_unit(tmp_path):
    path = _doc(tmp_path)
    text = path.read_text(encoding="utf-8")
    units = extract(path).units
    assert not [u for u in units if u.modality is Modality.REFERENCE]
    (host,) = [u for u in units if u.meta.get("references")]
    assert [(s["target"], s["ref_kind"]) for s in host.meta["references"]] == [
        ("b.md", "path"),
        ("https://example.org/x", "url"),
    ]
    lo, hi = host.origin.char_span
    assert "[B](b.md)" in text[lo:hi]


def test_cross_file_link_is_still_a_relation_from_the_host(tmp_path):
    _doc(tmp_path)
    extraction = pantldr.summarize(tmp_path, output="json").extraction
    by_id = {u.id: u for u in extraction.units}
    linked = [
        r
        for r in extraction.relations
        if r.src in by_id
        and r.dst in by_id
        and by_id[r.src].source.endswith("a.md")
        and by_id[r.dst].source.endswith("b.md")
    ]
    assert linked, "a.md -> b.md link must remain a relation"
    assert all("b.md" in by_id[r.src].content for r in linked)


def test_body_text_outranks_headings(tmp_path):
    path = _doc(tmp_path)
    result = extract(path)
    ranked = [result.units[i] for i in _ranked_unit_indexes(result)]
    headings = [i for i, u in enumerate(ranked) if u.meta.get("heading")]
    body = [i for i, u in enumerate(ranked) if not u.meta.get("heading")]
    assert max(body) < min(headings)
    deep = next(u for u in result.units if u.content.startswith("Second"))
    assert deep.structure == ("Guide", "More", "Deep")


def test_dotted_keys_are_not_file_references(tmp_path):
    path = tmp_path / "config.md"
    path.write_text(
        "Set safety.limits and context.memory; `fleet.permissions.mode` flips "
        "when run.settled fires, e.g. via Config.load.\n\n"
        "```yaml\nsafety.limits: 3\n```\n",
        encoding="utf-8",
    )
    specs = [s for u in extract(path).units for s in u.meta.get("references", [])]
    assert specs == []


def test_real_file_names_still_count_as_references(tmp_path):
    path = tmp_path / "files.md"
    path.write_text(
        "Run install.ps1, edit settings.yaml and `SETTINGS.YML`, then read "
        "../architecture/board-views.md and src/app/main.ts and src/kernels/solve.cu.\n\n"
        "See [the key](docs/odd.mode) too.\n",
        encoding="utf-8",
    )
    targets = [s["target"] for u in extract(path).units for s in u.meta.get("references", [])]
    assert targets == [
        "install.ps1",
        "settings.yaml",
        "SETTINGS.YML",
        "../architecture/board-views.md",
        "src/app/main.ts",
        "src/kernels/solve.cu",
        "docs/odd.mode",
    ]


def test_markdown_emits_no_section_containment_relations(tmp_path):
    result = extract(_doc(tmp_path))
    assert not [r for r in result.relations if r.evidence == "section containment"]
    body = next(u for u in result.units if u.content.startswith("A run"))
    assert body.structure == ("Guide", "Terms")


def _gappy(tmp_path, n=40):
    body = "\n\n".join(f"Paragraph {i} cites missing-{i}.md here." for i in range(n))
    (tmp_path / "g.md").write_text("# G\n\n" + body + "\n", encoding="utf-8")
    (tmp_path / "other.md").write_text("# Other\n\nSee g.md.\n", encoding="utf-8")
    return pantldr.summarize(tmp_path, output="json").extraction


def test_gaps_fit_in_full_when_they_fit(tmp_path):
    import json
    from pantldr.render import render

    extraction = _gappy(tmp_path, 3)
    out = json.loads(render(extraction, output="json", budget=10**6))
    dropped = out["manifest"]["selection"]["dropped"] if "selection" not in out else out["selection"]["dropped"]
    assert dropped["gap_count"] == 0 and dropped["gap_runs"] == []
    assert len(out["gaps"]) == len(extraction.gaps) > 0


def test_omitted_gaps_are_runs_and_totals_always_show(tmp_path):
    import hashlib
    import json
    from pantldr.render import BudgetTooSmall, render

    extraction = _gappy(tmp_path)
    total = len(extraction.gaps)
    assert total >= 40
    full = len(render(extraction, output="json", budget=10**7).encode())
    budget = full // 3
    payload = render(extraction, output="json", budget=budget)
    assert len(payload.encode()) <= budget
    out = json.loads(payload)
    selection = out.get("selection") or out["manifest"]["selection"]
    dropped = selection["dropped"]
    assert sum(selection["gap_totals"].values()) == total
    shown = len(out["gaps"])
    assert dropped["gap_count"] == total - shown > 0
    assert sum(run["count"] for run in dropped["gap_runs"]) == dropped["gap_count"]
    from pantldr.bundle import project

    ids = [g.id for g in project(extraction, set()).gaps][shown:]
    position = 0
    for run in dropped["gap_runs"]:
        chunk = ids[position : position + run["count"]]
        assert run["sha256"] == hashlib.sha256("\n".join(chunk).encode()).hexdigest()
        position += run["count"]
    for shape in ("md", "ansi", "html", "jsonl"):
        try:
            text = render(extraction, output=shape, budget=budget)
        except BudgetTooSmall:
            continue
        assert len(text.encode()) <= budget
        if shape in ("md", "ansi"):
            assert "gap" in text.lower() and "totals" in text.lower()


def test_budgeted_output_digests_fusion_candidates(tmp_path):
    import hashlib
    import json
    from pantldr.render import render

    _doc(tmp_path)
    extraction = pantldr.summarize(tmp_path, output="json").extraction
    full = json.loads(render(extraction, output="json"))["manifest"]["fusion"]["candidates"]
    assert any(full.values())
    budgeted = json.loads(render(extraction, output="json", budget=10**7))
    record = budgeted["manifest"]["fusion"]["candidates"]
    canonical = json.dumps(full, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    assert record["sha256"] == hashlib.sha256(canonical.encode()).hexdigest()
    assert record["counts"] == {k: len(v) for k, v in sorted(full.items())}
