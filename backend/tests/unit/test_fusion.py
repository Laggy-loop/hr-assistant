"""Pure RRF fusion unit tests (FR-01; moved from the integration suite to the
unit layer per PLATFORM-STANDARDS §5.3)."""

from hr_assistant.features.qa.domain.fusion import rrf_fuse


def _row(cid: str) -> tuple:
    return (cid, "doc-x", "تیتل", "1", "v1", "company_policy", "2026-01-01", "متن")


def test_rrf_prefers_items_in_both_lists() -> None:
    dense = [_row("a"), _row("b"), _row("c")]
    lex = [_row("b"), _row("d"), _row("a")]
    fused = rrf_fuse(dense, lex, rrf_k=60, k_final=5)
    # b appears in both lists (rank2+rank1) -> should beat a (1+4) and c/d
    assert fused[0].chunk_id == "b"
    assert fused[0].dense_rank == 2 and fused[0].lex_rank == 1


def test_rrf_k_final_truncates() -> None:
    dense = [_row(x) for x in ("a", "b", "c", "d", "e")]
    fused = rrf_fuse(dense, [], rrf_k=60, k_final=3)
    assert [f.chunk_id for f in fused] == ["a", "b", "c"]


def test_rrf_lex_only_leg() -> None:
    fused = rrf_fuse([], [_row("x"), _row("y")], rrf_k=60, k_final=5)
    assert [f.chunk_id for f in fused] == ["x", "y"]
    assert fused[0].lex_rank == 1 and fused[0].dense_rank is None
