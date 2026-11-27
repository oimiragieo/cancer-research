"""Bidirectional tests for exact rational oncology witnesses (W01-W06)."""

from __future__ import annotations

from fractions import Fraction

from algorithms.oncology_witnesses import (
    _lv_discrete_step,
    all_witnesses,
    verify_all_witnesses,
)


def test_all_exact_witnesses_pass() -> None:
    report = verify_all_witnesses()
    assert report["n_witnesses"] == 6
    assert report["n_passed"] == 6
    assert report["all_passed"] is True
    for w in all_witnesses():
        assert w.passed is True
        assert w.positive_example_holds is True
        assert w.counterexample_holds is True
        assert w.witness_kind in {"exact_rational_bound", "exact_worked_example_and_counterexample"}
        assert w.exact_values


def test_lv_exact_rational_step_is_nonnegative_and_exact() -> None:
    s_next, r_next = _lv_discrete_step(
        Fraction(3, 5),
        Fraction(1, 20),
        k_cap=Fraction(1),
        r_s=Fraction(1, 4),
        r_r=Fraction(1, 5),
        alpha_sr=Fraction(8, 5),
        alpha_rs=Fraction(1, 2),
        delta_s=Fraction(2),
        u=Fraction(1),
    )
    assert isinstance(s_next, Fraction)
    assert isinstance(r_next, Fraction)
    assert s_next == Fraction(0)
    assert r_next >= Fraction(0)
