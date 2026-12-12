"""Plain-text tables printed by the ``design`` and ``impacts`` commands."""

from __future__ import annotations

from .model import Design, ImpactRow
from .params import PERIODS, Params


def design_text(design: Design, params: Params) -> str:
    lines = [
        "Revenue-neutral TOU design (solved on after-response, sample-weighted determinants)",
        "",
        f"Revenue requirement (RR)           ${design.revenue_requirement:>15,.2f}",
        f"Proposed customer charges          ${design.customer_charge_revenue:>15,.2f}",
        f"x, neutral energy level            {design.x_post:>16.7f} $/kWh",
        "",
        f"{'Period':<18}{'Multiplier':>11}{'Rate $/kWh':>13}",
    ]
    for name, mult, rate in zip(PERIODS, design.multipliers, design.rates, strict=True):
        lines.append(f"{name:<18}{mult:>11.4f}{rate:>13.5f}")
    lines += [
        "",
        f"Revenue at rounded rates           ${design.revenue_rounded:>15,.2f}",
        f"Rounding residual                  ${design.residual:>15,.2f}"
        f"  (bound ${design.residual_bound:,.2f})",
        f"x if designed on pre-response use  {design.x_pre:>16.7f} $/kWh",
        f"Erosion if designed on pre-response usage  ${design.erosion:,.2f}"
        f"  ({design.erosion / design.revenue_requirement:.2%} of RR)",
    ]
    return "\n".join(lines)


def impacts_text(
    percentiles: list[tuple[int, float]], rows: list[ImpactRow], params: Params
) -> str:
    lines = ["Weighted bill change, current tiered rate to TOU after load response", ""]
    lines.append("Percentile" + "".join(f"{'P' + str(p):>9}" for p, _ in percentiles))
    lines.append("Change    " + "".join(f"{v:>9.1%}" for _, v in percentiles))
    lines += [
        "",
        f"{'Group':<15}{'Customers':>11}{'Share > +' + format(params.bill_threshold, '.0%'):>14}"
        f"{'Mean change':>14}",
    ]
    for row in rows:
        lines.append(
            f"{row.group:<15}{row.customers:>11,.0f}{row.share_above:>14.1%}{row.mean_change:>14.1%}"
        )
    lines += [
        "",
        "Sample estimates from 30-50 meters per stratum, with no standard error;",
        "a stratum share near 50% on 40 meters carries a standard error of about 8 points.",
    ]
    return "\n".join(lines)
