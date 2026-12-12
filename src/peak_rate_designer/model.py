"""Python reference for the rate design: response, determinants, solve, bills, impacts.

Everything here is plain numpy so that the workbook formulas can be checked against it
cell by cell.  Seasonal kWh arrays have columns ordered like ``params.PERIODS``.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from .params import SUMMER_MONTHS, Params, excel_round
from .sample import Sample


def summer_mask() -> np.ndarray:
    return np.isin(np.arange(1, 13), SUMMER_MONTHS)


def shift_usage(
    on: np.ndarray, off: np.ndarray, price_ratio: float | np.ndarray, sigma: float | np.ndarray
) -> tuple[np.ndarray, np.ndarray]:
    """Move kWh between periods, holding the total fixed.

    The on/off ratio R scales as R_new = R_old * ratio**(-sigma), where ``ratio`` is the
    on-peak over off-peak price ratio (1 under a flat marginal price).
    """
    gain = np.power(price_ratio, -np.asarray(sigma, dtype=float))
    total = on + off
    new_on = total * gain * on / (off + gain * on)
    return new_on, total - new_on


def customer_sigma(sample: Sample, params: Params) -> np.ndarray:
    return np.array(params.sigmas)[sample.segment_index]


def respond(sample: Sample, params: Params) -> tuple[np.ndarray, np.ndarray]:
    """Post-response monthly on/off kWh for every customer."""
    ratio = np.where(summer_mask(), params.price_ratios[0], params.price_ratios[1])
    sigma = customer_sigma(sample, params)[:, None]
    return shift_usage(sample.on, sample.off, ratio[None, :], sigma)


def seasonal(on: np.ndarray, off: np.ndarray) -> np.ndarray:
    """(n, 4) seasonal totals: summer on, summer off, winter on, winter off."""
    s = summer_mask()
    return np.column_stack([on[:, s].sum(1), off[:, s].sum(1), on[:, ~s].sum(1), off[:, ~s].sum(1)])


@dataclass(frozen=True)
class Determinants:
    total: np.ndarray
    tier2: np.ndarray
    pre: np.ndarray
    post: np.ndarray


def determinants(sample: Sample, params: Params) -> Determinants:
    monthly = sample.on + sample.off
    tier2 = np.maximum(monthly - params.block_limit, 0.0).sum(axis=1)
    on2, off2 = respond(sample, params)
    return Determinants(
        total=monthly.sum(axis=1),
        tier2=tier2,
        pre=seasonal(sample.on, sample.off),
        post=seasonal(on2, off2),
    )


def discount_factor(sample: Sample, params: Params) -> np.ndarray:
    return 1.0 - params.low_income_discount * sample.low_income


def current_bills(sample: Sample, params: Params, det: Determinants) -> np.ndarray:
    energy = params.tier1_rate * (det.total - det.tier2) + params.tier2_rate * det.tier2
    return 12 * params.customer_charge_current + discount_factor(sample, params) * energy


def tou_bills(sample: Sample, params: Params, kwh: np.ndarray, rates: np.ndarray) -> np.ndarray:
    return 12 * params.customer_charge_new + discount_factor(sample, params) * (kwh @ rates)


def weighted_period_kwh(sample: Sample, params: Params, kwh: np.ndarray) -> np.ndarray:
    """Per period: sum of weight * (1 - discount * low_income) * kWh."""
    scale = sample.weight * discount_factor(sample, params)
    return scale @ kwh


@dataclass(frozen=True)
class Design:
    """Result of the closed-form solve and the rounding and erosion bookkeeping."""

    revenue_requirement: float
    customer_charge_revenue: float
    weighted_pre: np.ndarray
    weighted_post: np.ndarray
    multipliers: np.ndarray
    x_post: float
    x_pre: float
    rates_unrounded: np.ndarray
    rates: np.ndarray
    revenue_rounded: float
    residual: float
    residual_bound: float
    revenue_pre_design: float
    erosion: float


def closed_form_x(
    revenue_requirement: float,
    customer_charge_revenue: float,
    weighted: np.ndarray,
    mult: np.ndarray,
) -> float:
    """x = (RR - weighted customer charges) / sum(multiplier * weighted kWh)."""
    return (revenue_requirement - customer_charge_revenue) / float(mult @ weighted)


def design_rate(sample: Sample, params: Params, det: Determinants | None = None) -> Design:
    det = det or determinants(sample, params)
    rr = float(sample.weight @ current_bills(sample, params, det))
    cc_rev = float(sample.weight.sum()) * params.customer_charge_new * 12
    mult = np.array(params.multipliers)
    w_pre = weighted_period_kwh(sample, params, det.pre)
    w_post = weighted_period_kwh(sample, params, det.post)
    x_post = closed_form_x(rr, cc_rev, w_post, mult)
    x_pre = closed_form_x(rr, cc_rev, w_pre, mult)
    unrounded = x_post * mult
    rates = np.array([excel_round(r, params.rate_decimals) for r in unrounded])
    revenue_rounded = cc_rev + float(rates @ w_post)
    bound = 0.5 * 10.0 ** (-params.rate_decimals) * float(w_post.sum())
    revenue_pre_design = cc_rev + x_pre * float(mult @ w_post)
    return Design(
        revenue_requirement=rr,
        customer_charge_revenue=cc_rev,
        weighted_pre=w_pre,
        weighted_post=w_post,
        multipliers=mult,
        x_post=x_post,
        x_pre=x_pre,
        rates_unrounded=unrounded,
        rates=rates,
        revenue_rounded=revenue_rounded,
        residual=revenue_rounded - rr,
        residual_bound=bound,
        revenue_pre_design=revenue_pre_design,
        erosion=rr - revenue_pre_design,
    )


def bisect_neutral_x(
    sample: Sample, params: Params, kwh: np.ndarray, revenue_requirement: float
) -> float:
    """Independent check on the closed form: bisect on x using full per-customer bills."""
    mult = np.array(params.multipliers)

    def revenue(x: float) -> float:
        return float(sample.weight @ tou_bills(sample, params, kwh, x * mult))

    lo, hi = 0.0, 1.0
    for _ in range(200):
        mid = 0.5 * (lo + hi)
        if revenue(mid) < revenue_requirement:
            lo = mid
        else:
            hi = mid
    return 0.5 * (lo + hi)


def bill_change(sample: Sample, params: Params, design: Design, det: Determinants) -> np.ndarray:
    """Fractional change from the current bill to the TOU bill after load response."""
    current = current_bills(sample, params, det)
    return tou_bills(sample, params, det.post, design.rates) / current - 1.0


def weighted_quantile(values: np.ndarray, weights: np.ndarray, q: float) -> float:
    """Smallest value whose cumulative weight reaches q of the total (stable, total order)."""
    order = np.lexsort((np.arange(len(values)), values))
    cum = np.cumsum(weights[order])
    idx = int(np.searchsorted(cum, q * cum[-1] - 1e-9 * cum[-1], side="left"))
    return float(values[order][min(idx, len(values) - 1)])


@dataclass(frozen=True)
class ImpactRow:
    group: str
    customers: float
    share_above: float
    mean_change: float


def group_masks(sample: Sample) -> list[tuple[str, np.ndarray]]:
    ones = np.ones(sample.n, dtype=bool)
    masks = [(f"Stratum {h}", sample.stratum == h) for h in (1, 2, 3, 4)]
    masks.append(("All customers", ones))
    masks.append(("EV owners", sample.ev == 1))
    masks.append(("Electric heat", sample.heat == 1))
    masks.append(("Low income", sample.low_income == 1))
    masks.append(("None of these", (sample.ev + sample.heat + sample.low_income) == 0))
    return masks


def impacts(sample: Sample, params: Params, change: np.ndarray) -> list[ImpactRow]:
    rows = []
    above = (change > params.bill_threshold).astype(float)
    for name, mask in group_masks(sample):
        w = sample.weight * mask
        total = float(w.sum())
        if total == 0.0:  # an empty group reports zeros, as the worksheet formulas do
            rows.append(ImpactRow(name, 0.0, 0.0, 0.0))
            continue
        rows.append(ImpactRow(name, total, float(w @ above) / total, float(w @ change) / total))
    return rows


PERCENTILES = (5, 25, 50, 75, 95)


def percentile_table(sample: Sample, change: np.ndarray) -> list[tuple[int, float]]:
    return [(p, weighted_quantile(change, sample.weight, p / 100)) for p in PERCENTILES]
