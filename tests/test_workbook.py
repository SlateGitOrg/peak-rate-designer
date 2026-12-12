from __future__ import annotations

import pytest
from openpyxl import load_workbook

from peak_rate_designer import layout as L
from peak_rate_designer.model import design_rate
from peak_rate_designer.recalc import compare, error_cells, recalculate
from peak_rate_designer.reference import expected_cells
from peak_rate_designer.workbook import build_workbook, formula_cells, functions_used

from .helpers import fixture_params, two_customer_sample


def test_sheet_order(workbook_path):
    assert load_workbook(workbook_path).sheetnames == list(L.SHEETS)


def test_only_whitelisted_functions_are_used(workbook_path):
    used = functions_used(workbook_path)
    assert used and used <= L.FORMULA_WHITELIST
    assert {"SUMPRODUCT", "INDEX", "ROUND", "IF", "MAX", "MIN", "SUM"} <= used


def test_formula_count_is_under_the_budget(workbook_path):
    assert 2000 < len(formula_cells(workbook_path)) < 2800


def test_sample_sheet_holds_values_only(workbook_path, sample):
    ws = load_workbook(workbook_path)["Sample"]
    assert ws.max_row == sample.n + 1 and ws.max_column == 6 + 24
    assert not any(
        isinstance(c.value, str) and c.value.startswith("=") for r in ws.iter_rows() for c in r
    )
    assert ws["C2"].value == sample.weight[0]
    assert ws["G2"].value == sample.on[0, 0] and ws["AD2"].value == sample.off[0, 11]


def test_tier_two_kwh_is_a_sumproduct_over_monthly_totals(workbook_path):
    formula = load_workbook(workbook_path)["Determinants"]["D2"].value
    assert formula.startswith("=SUMPRODUCT(") and "Inputs!$B$3" in formula


def test_every_checked_cell_matches_the_reference(recalculated, expected):
    cells, _, _ = expected
    assert len(cells) > 2400
    diffs = compare(cells, recalculated)
    assert diffs == [], [str(d) for d in diffs[:5]]


def test_every_checked_sheet_is_covered(expected):
    cells, _, _ = expected
    sheets = {sheet for sheet, _ in cells}
    assert {"DETERMINANTS", "SOLVE", "BILLS", "IMPACTS", "CHECKS", "INPUTS"} <= sheets


def test_no_excel_error_values(recalculated):
    assert error_cells(recalculated) == []
    assert len(recalculated) > 7000


def test_checks_sheet_passes(recalculated):
    for r in L.CHECK_ROWS:
        assert recalculated[("CHECKS", f"C{r}")] == 1
    assert recalculated[("CHECKS", L.CHECK_ALL)] == 1


def test_solved_level_and_rates_match_python(recalculated, sample, params):
    d = design_rate(sample, params)
    assert recalculated[("SOLVE", "B15")] == pytest.approx(d.x_post, abs=1e-12)
    for k, r in enumerate(L.SOLVE_PERIOD_ROWS):
        assert recalculated[("SOLVE", f"F{r}")] == pytest.approx(d.rates[k], abs=1e-12)
    assert abs(recalculated[("SOLVE", "B18")]) <= recalculated[("SOLVE", "B19")]
    assert recalculated[("SOLVE", "B21")] == pytest.approx(d.erosion, abs=0.01)


def test_impacts_sheet_reports_weighted_shares(recalculated, expected):
    _, design, _ = expected
    assert recalculated[("IMPACTS", "B2")] == pytest.approx(14000)
    assert recalculated[("IMPACTS", "B6")] == pytest.approx(42000)
    shares = [recalculated[("IMPACTS", f"C{r}")] for r in (2, 3, 4, 5)]
    assert shares[0] == max(shares) and design.rates[0] > 0


@pytest.fixture(scope="module")
def fixture_values(tmp_path_factory):
    path = build_workbook(
        two_customer_sample(), fixture_params(), tmp_path_factory.mktemp("fx") / "fx.xlsx"
    )
    return recalculate(path)


def test_workbook_reproduces_the_two_customer_fixture(fixture_values):
    v = fixture_values
    assert v[("SOLVE", "B3")] == pytest.approx(2148.00)
    assert v[("SOLVE", "B15")] == pytest.approx(0.0827778, abs=5e-8)
    assert v[("SOLVE", "E7")] == pytest.approx(0.1655556, abs=5e-8)
    assert v[("BILLS", "B2")] == pytest.approx(744.00) and v[("BILLS", "B3")] == pytest.approx(1404)
    # The workbook bills at rates rounded to $0.00001: a few cents from $776.00 and $1,372.00.
    assert v[("BILLS", "D2")] == pytest.approx(776.00, abs=0.05)
    assert v[("BILLS", "D3")] == pytest.approx(1372.00, abs=0.05)
    assert v[("BILLS", "E2")] == pytest.approx(0.0430, abs=5e-5)
    assert v[("BILLS", "E3")] == pytest.approx(-0.0228, abs=5e-5)


def test_fixture_workbook_agrees_with_the_reference_and_has_no_errors(fixture_values):
    cells, _, _ = expected_cells(two_customer_sample(), fixture_params())
    assert compare(cells, fixture_values) == []
    assert error_cells(fixture_values) == []
    assert fixture_values[("IMPACTS", "B4")] == 0  # empty strata do not divide by zero


def test_compare_flags_a_wrong_cell_and_a_missing_cell(expected, recalculated):
    cells, _, _ = expected
    tampered = dict(recalculated)
    tampered[("SOLVE", "B3")] = float(tampered[("SOLVE", "B3")]) + 1.0
    del tampered[("BILLS", "B2")]
    found = {(d.sheet, d.cell) for d in compare(cells, tampered)}
    assert ("SOLVE", "B3") in found and ("BILLS", "B2") in found
