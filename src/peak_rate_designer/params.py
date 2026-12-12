"""Rate parameters shared by the Python reference and the workbook builder."""

from __future__ import annotations

import math
from dataclasses import dataclass

SUMMER_MONTHS = (6, 7, 8, 9)
PERIODS = ("Summer on-peak", "Summer off-peak", "Winter on-peak", "Winter off-peak")
SEGMENTS = ("General", "Electric heat", "EV owner")


def excel_round(value: float, digits: int) -> float:
    """Round half away from zero, the way the ROUND worksheet function does."""
    scale = 10.0**digits
    # The 1e-9 nudge keeps binary representation error (2.675 stored as 2.67499...) from
    # rounding a decimal tie down. It differs from the real ROUND only for values within
    # 1e-9 of a half-step below a tie, which the rates and multipliers here never are.
    scaled = math.floor(abs(value) * scale + 0.5 + 1e-9)
    return math.copysign(scaled / scale, value) if value else 0.0


@dataclass(frozen=True)
class Params:
    """Current tiered rate, proposed time-of-use structure and load-response elasticities."""

    customer_charge_current: float = 12.0
    block_limit: float = 600.0
    tier1_rate: float = 0.118
    tier2_rate: float = 0.149
    low_income_discount: float = 0.20
    customer_charge_new: float = 15.0
    rate_decimals: int = 5
    bill_threshold: float = 0.10
    population: float = 42000.0
    # Marginal cost per kWh: summer on, summer off, winter on, winter off ($/kWh).
    marginal_costs: tuple[float, float, float, float] = (0.168, 0.060, 0.096, 0.057)
    sigma_general: float = 0.10
    sigma_heat: float = 0.15
    sigma_ev: float = 0.40

    @property
    def multipliers(self) -> tuple[float, float, float, float]:
        base = self.marginal_costs[1]
        a, b, c, d = (excel_round(cost / base, 4) for cost in self.marginal_costs)
        return (a, b, c, d)

    @property
    def sigmas(self) -> tuple[float, float, float]:
        """Elasticity of substitution for General, Electric heat, EV owner."""
        return (self.sigma_general, self.sigma_heat, self.sigma_ev)

    @property
    def price_ratios(self) -> tuple[float, float]:
        """On-peak over off-peak price ratio for summer and for winter."""
        m = self.multipliers
        return (m[0] / m[1], m[2] / m[3])
