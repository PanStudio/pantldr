"""Human shapes are best-effort under a budget; json and jsonl stay exact (D-073)."""

from __future__ import annotations

import random
from pathlib import Path

import pytest

import pantldr
from pantldr.render import BudgetTooSmall, render


def _size(payload: str | bytes) -> int:
    return len(payload if isinstance(payload, bytes) else payload.encode("utf-8"))


def _render(result, output: str, budget: int) -> str | bytes:
    if output == "pdf":
        from pantldr.share import render_pdf

        return render_pdf(result, budget=budget)
    return render(result, output=output, budget=budget)


@pytest.fixture(scope="module")
def non_monotone(tmp_path_factory: pytest.TempPathFactory):
    # 121 units whose last selected unit removes a larger run record than it
    # adds: human output shrinks at prefix 120 (measured for md, ansi, html).
    root = tmp_path_factory.mktemp("nm")
    rng = random.Random(1)
    blocks = [("x" if i % 3 else "word " * rng.randint(1, 40)) for i in range(120)]
    (root / "a.md").write_text("# T\n\n" + "\n\n".join(blocks), encoding="utf-8")
    return pantldr.summarize(str(root), output="json").extraction


def _minimum(result, output: str) -> int:
    with pytest.raises(BudgetTooSmall) as refused:
        _render(result, output, 1)
    return refused.value.required


@pytest.mark.parametrize("output", ["md", "ansi", "html"])
def test_human_output_is_valid_and_in_budget_across_budgets(non_monotone, output) -> None:
    minimum = _minimum(non_monotone, output)
    full = _size(render(non_monotone, output=output, budget=10**9))
    for budget in range(minimum, full + 1, max(1, (full - minimum) // 40)):
        payload = _render(non_monotone, output, budget)
        assert _size(payload) <= budget


@pytest.mark.parametrize("output", ["md", "ansi", "html", "json", "jsonl", "pdf"])
def test_retry_at_every_reported_minimum_succeeds(non_monotone, output) -> None:
    if output == "pdf":
        pytest.importorskip("pymupdf")
    for budget in (1, 500, 2000):
        try:
            _render(non_monotone, output, budget)
        except BudgetTooSmall as refused:
            payload = _render(non_monotone, output, refused.required)
            assert _size(payload) <= refused.required


@pytest.mark.parametrize("output", ["json", "jsonl"])
def test_machine_minimum_equals_brute_force(non_monotone, output) -> None:
    reported = _minimum(non_monotone, output)
    least = next(
        budget
        for budget in range(max(1, reported - 400), reported + 1)
        if _fits(non_monotone, output, budget)
    )
    assert least == reported


def _fits(result, output: str, budget: int) -> bool:
    try:
        _render(result, output, budget)
    except BudgetTooSmall:
        return False
    return True
