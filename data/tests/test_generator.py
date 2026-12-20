"""Synthetic generator tests (M1): determinism + fixture invariants (BUILD-SPEC §11).

Fixture semantics encode the F2 acceptance expectations:
- P-INTRO (low steady participation) must NOT drift  -> no alert expected (AT-F2-02)
- P-TALK gradual participation drop                  -> alert tier B expected
- P-NEW rising task slip                             -> alert tier A expected
- P-MGR multi-signal drift (tasks + participation)   -> alert tier C expected
- P-CTRL stable                                      -> no alert expected
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from docx import Document as DocxDocument

from data.synthetic.generate import LABOR_DOCS, N_WEEKS, generate

pytest.importorskip("docx")


@pytest.fixture(scope="module")
def generated(tmp_path_factory) -> dict[str, Path]:
    out1 = tmp_path_factory.mktemp("gen1")
    out2 = tmp_path_factory.mktemp("gen2")
    golden1 = out1 / "golden_f1.jsonl"
    golden2 = out2 / "golden_f1.jsonl"
    generate(out_dir=out1, golden_path=golden1, seed=42)
    generate(out_dir=out2, golden_path=golden2, seed=42)
    return {"out1": out1, "out2": out2, "golden1": golden1, "golden2": golden2}


def _jsonl(path: Path) -> list[dict]:
    return [
        json.loads(line)
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]


def _docx_text(path: Path) -> list[str]:
    return [p.text for p in DocxDocument(str(path)).paragraphs if p.text.strip()]


# --- determinism -------------------------------------------------------------


def test_json_outputs_identical_across_runs(generated) -> None:
    o1, o2 = generated["out1"], generated["out2"]
    for name in (
        "meta.json",
        "people.json",
        "tasks.jsonl",
        "checkins.jsonl",
        "golden_f1.jsonl",
    ):
        p1, p2 = o1 / name, o2 / name
        if name == "golden_f1.jsonl":  # golden path was overridden per-run
            p1, p2 = generated["golden1"], generated["golden2"]
        assert p1.read_bytes() == p2.read_bytes(), f"{name} is not deterministic"


def test_timeline_meta_pins_the_reference_date(generated) -> None:
    """The timeline is frozen, so meta.json states the date it is observed
    from: the Monday after its last week (M7 - never the wall clock)."""
    meta = json.loads((generated["out1"] / "meta.json").read_text("utf-8"))
    assert meta["synthetic"] is True
    assert meta["anchor_monday"] == "2026-11-02"
    assert meta["weeks"] == 12
    assert meta["reference_now"] == "2026-11-09"


def test_policy_docx_declares_its_category(generated) -> None:
    """Every policy document carries its category as a metadata line. Role
    access to the knowledge base is decided per category, and the parser
    defaults to company_policy when the line is missing - so a ministry
    document without it would be filed as company policy (M7)."""
    for path in sorted((generated["out1"] / "policies").glob("*.docx")):
        doc_id = path.stem.rsplit("-v", 1)[0]
        expected = "labor_ministry" if doc_id in LABOR_DOCS else "company_policy"
        lines = _docx_text(path)
        assert f"دسته سند: {expected}" in lines, (
            f"{path.name} does not declare {expected}"
        )


def test_docx_text_identical_across_runs(generated) -> None:
    o1, o2 = generated["out1"], generated["out2"]
    for rel in (
        "policies/doc-leave-v1.docx",
        "policies/doc-leave-v2.docx",
        "policies/doc-insurance-v1.docx",
        "policies/doc-benefits-v2.docx",
        "minutes/meeting-2026-W34.docx",
        "minutes/meeting-2026-W45.docx",
    ):
        assert _docx_text(o1 / rel) == _docx_text(o2 / rel), (
            f"{rel} text is not deterministic"
        )


def test_weekly_count_matches_spec(generated) -> None:
    minutes = list((generated["out1"] / "minutes").glob("meeting-*.docx"))
    assert len(minutes) == N_WEEKS
    assert len(_jsonl(generated["out1"] / "tasks.jsonl")) > 0


# --- fixture semantics -------------------------------------------------------


def test_people_fixture_semantics(generated) -> None:
    people = {
        p["internal_id"]: p
        for p in json.loads((generated["out1"] / "people.json").read_text("utf-8"))
    }
    assert people["mgr"]["role"] == "manager"
    assert people["new"]["sensitivity"] == "low"  # non-critical -> tier A
    assert people["inf"]["status"] == "informal"  # no personal record scenario (FR-05)
    assert people["hr"]["role"] == "hr" and people["ceo"]["role"] == "ceo"
    # every team member reports to the manager
    for internal in ("intro", "talk", "new", "ctrl", "inf"):
        assert people[internal]["manager_internal_id"] == "mgr"


def _weekly_participation(out: Path, internal_name: str) -> list[int]:
    """Count statements per week for one person from minutes docx text."""
    counts: list[int] = []
    for path in sorted((out / "minutes").glob("meeting-*.docx")):
        n = 0
        for line in _docx_text(path):
            if line.startswith(f"{internal_name}:"):
                n += 1
        counts.append(n)
    return counts


def test_intro_is_low_and_steady(generated) -> None:
    weeks = _weekly_participation(generated["out1"], "سارا محمودی")
    assert weeks == [1] * N_WEEKS  # flat baseline -> no alert expected


def test_talk_has_gradual_drop(generated) -> None:
    weeks = _weekly_participation(generated["out1"], "امیر رستمی")
    first_half, second_half = weeks[:6], weeks[6:]
    assert sum(first_half) > sum(second_half)  # drop -> alert tier B expected
    assert sum(second_half) >= 2  # not silence, a gradual decline


def test_ctrl_is_stable(generated) -> None:
    weeks = _weekly_participation(generated["out1"], "مریم فرهادی")
    assert weeks == [3] * N_WEEKS


def test_new_slip_rate_rises(generated) -> None:
    tasks = _jsonl(generated["out1"] / "tasks.jsonl")
    people = {
        p["internal_id"]: p
        for p in json.loads((generated["out1"] / "people.json").read_text("utf-8"))
    }
    pid = people["new"]["pid"]
    own = [t for t in tasks if t["assignee_pid"] == pid]
    by_week = {}
    for t in own:
        by_week.setdefault(t["due_date"], []).append(t["status"] == "overdue")
    early = [x for k in sorted(by_week)[1:4] for x in by_week[k]]
    late = [x for k in sorted(by_week)[-4:] for x in by_week[k]]
    assert sum(late) > sum(early)  # drift -> tier A expected


def test_mgr_drifts_on_multiple_signals(generated) -> None:
    # signal 1: participation drops
    weeks = _weekly_participation(generated["out1"], "حسین الهی")
    assert sum(weeks[:6]) > sum(weeks[6:])
    # signal 2: task slip rises
    tasks = _jsonl(generated["out1"] / "tasks.jsonl")
    people = {
        p["internal_id"]: p
        for p in json.loads((generated["out1"] / "people.json").read_text("utf-8"))
    }
    own = [t for t in tasks if t["assignee_pid"] == people["mgr"]["pid"]]
    by_date = {}
    for t in own:
        by_date.setdefault(t["due_date"], []).append(t["status"] == "overdue")
    ordered = [x for k in sorted(by_date) for x in by_date[k]]
    assert sum(ordered[-6:]) > sum(ordered[:6])


# --- policy documents --------------------------------------------------------


def _clauses(path: Path) -> dict[str, str]:
    out: dict[str, str] = {}
    for line in _docx_text(path):
        if line.startswith("ماده "):
            no = line.split(".", 1)[0].replace("ماده ", "").strip()
            out[no] = line
    return out


@pytest.mark.parametrize("doc_id", ["doc-leave", "doc-insurance", "doc-benefits"])
def test_v2_differs_in_exactly_one_clause(generated, doc_id: str) -> None:
    v1 = _clauses(generated["out1"] / "policies" / f"{doc_id}-v1.docx")
    v2 = _clauses(generated["out1"] / "policies" / f"{doc_id}-v2.docx")
    assert set(v1) == set(v2)  # same clause numbers
    diff = [no for no in v1 if v1[no] != v2[no]]
    assert len(diff) == 1, (
        f"{doc_id}: v1/v2 must differ in exactly one clause (AT-F1-04), got {diff}"
    )


def test_golden_items_reference_existing_clauses(generated) -> None:
    golden = _jsonl(generated["golden1"])
    # FR-GT-02: in_scope items may also target the labor_ministry docs
    clauses = {
        doc: _clauses(generated["out1"] / "policies" / f"{doc}-v1.docx")
        for doc in (
            "doc-leave",
            "doc-insurance",
            "doc-benefits",
            "doc-labor-leave",
            "doc-labor-hours",
        )
    }
    # FR-GT-02: the clause-reference guarantee applies to in_scope items only
    # (personal items are answerable but target no policy clause)
    answerable = [g for g in golden if g.get("kind", "in_scope") == "in_scope"]
    assert len(answerable) >= 10
    assert sum(1 for g in golden if not g["answerable"]) >= 3  # out-of-corpus present
    for g in answerable:
        assert g["expected_clause_no"] in clauses[g["expected_doc"]], g["q_id"]
