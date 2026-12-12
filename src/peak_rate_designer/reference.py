"""Expected value of every checked workbook cell, computed from the Python reference."""

from __future__ import annotations

from dataclasses import dataclass

from . import layout as L
from .model import (
    Design,
    Determinants,
    bill_change,
    current_bills,
    design_rate,
    determinants,
    impacts,
    tou_bills,
)
from .params import Params
from .sample import Sample

DOLLARS = (0.01, 0.0)
RATE = (1e-12, 0.0)
KWH = (1e-6, 1e-12)
FRACTION = (1e-9, 0.0)
EXACT = (1e-9, 0.0)


@dataclass(frozen=True)
class Expect:
    value: float
    abs_tol: float
    rel_tol: float


def _put(cells: dict, sheet: str, coord: str, value: float, tol: tuple[float, float]) -> None:
    cells[(sheet.upper(), coord)] = Expect(float(value), tol[0], tol[1])


def expected_cells(
    sample: Sample, params: Params
) -> tuple[dict[tuple[str, str], Expect], Design, Determinants]:
    det = determinants(sample, params)
    design = design_rate(sample, params, det)
    current = current_bills(sample, params, det)
    before = tou_bills(sample, params, det.pre, design.rates)
    after = tou_bills(sample, params, det.post, design.rates)
    change = bill_change(sample, params, design, det)
    flag = (change > params.bill_threshold).astype(float)
    cells: dict[tuple[str, str], Expect] = {}

    for k, r in enumerate(L.PERIOD_ROWS):
        _put(cells, "Inputs", f"C{r}", design.multipliers[k], RATE)
    ratio_s, ratio_w = params.price_ratios
    for sigma, r in zip(params.sigmas, L.SIGMA_ROWS, strict=True):
        _put(cells, "Inputs", f"C{r}", ratio_s ** (-sigma), RATE)
        _put(cells, "Inputs", f"D{r}", ratio_w ** (-sigma), RATE)

    for i in range(sample.n):
        r = i + 2
        _put(cells, "Determinants", f"B{r}", sample.segment_index[i] + 1, EXACT)
        _put(cells, "Determinants", f"C{r}", det.total[i], KWH)
        _put(cells, "Determinants", f"D{r}", det.tier2[i], KWH)
        for k in range(4):
            _put(cells, "Determinants", f"{L.DET['pre'][k]}{r}", det.pre[i, k], KWH)
            _put(cells, "Determinants", f"{L.DET['post'][k]}{r}", det.post[i, k], KWH)
        _put(cells, "Bills", f"B{r}", current[i], DOLLARS)
        _put(cells, "Bills", f"C{r}", before[i], DOLLARS)
        _put(cells, "Bills", f"D{r}", after[i], DOLLARS)
        _put(cells, "Bills", f"E{r}", change[i], FRACTION)
        _put(cells, "Bills", f"F{r}", flag[i], EXACT)

    mult = design.multipliers
    s = L.SOLVE
    _put(cells, "Solve", s["customers"], sample.weight.sum(), KWH)
    _put(cells, "Solve", s["rr"], design.revenue_requirement, DOLLARS)
    _put(cells, "Solve", s["cc_revenue"], design.customer_charge_revenue, DOLLARS)
    for k, r in enumerate(L.SOLVE_PERIOD_ROWS):
        _put(cells, "Solve", f"B{r}", mult[k], RATE)
        _put(cells, "Solve", f"C{r}", design.weighted_pre[k], KWH)
        _put(cells, "Solve", f"D{r}", design.weighted_post[k], KWH)
        _put(cells, "Solve", f"E{r}", design.rates_unrounded[k], RATE)
        _put(cells, "Solve", f"F{r}", design.rates[k], RATE)
    _put(cells, "Solve", f"C{L.SOLVE_TOTAL_ROW}", design.weighted_pre.sum(), KWH)
    _put(cells, "Solve", f"D{L.SOLVE_TOTAL_ROW}", design.weighted_post.sum(), KWH)
    _put(cells, "Solve", s["sum_pre"], mult @ design.weighted_pre, KWH)
    _put(cells, "Solve", s["sum_post"], mult @ design.weighted_post, KWH)
    _put(cells, "Solve", s["x_post"], design.x_post, RATE)
    _put(cells, "Solve", s["x_pre"], design.x_pre, RATE)
    _put(cells, "Solve", s["revenue_rounded"], design.revenue_rounded, DOLLARS)
    _put(cells, "Solve", s["residual"], design.residual, DOLLARS)
    _put(cells, "Solve", s["bound"], design.residual_bound, DOLLARS)
    _put(cells, "Solve", s["revenue_pre_design"], design.revenue_pre_design, DOLLARS)
    _put(cells, "Solve", s["erosion"], design.erosion, DOLLARS)
    _put(cells, "Solve", s["erosion_share"], design.erosion / design.revenue_requirement, FRACTION)

    for k, row in enumerate(impacts(sample, params, change)):
        r = L.IMPACT_FIRST_ROW + k
        _put(cells, "Impacts", f"B{r}", row.customers, KWH)
        _put(cells, "Impacts", f"C{r}", row.share_above, FRACTION)
        _put(cells, "Impacts", f"D{r}", row.mean_change, FRACTION)

    for r in L.CHECK_ROWS:
        _put(cells, "Checks", f"C{r}", 1.0, EXACT)
    _put(cells, "Checks", L.CHECK_ALL, 1.0, EXACT)
    return cells, design, det
