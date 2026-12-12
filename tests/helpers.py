"""Shared fixtures-as-functions for the test modules."""

from __future__ import annotations

import re

import numpy as np

from peak_rate_designer.params import Params
from peak_rate_designer.sample import Sample

ANSI = re.compile(r"\x1b\[[0-9;]*m")


def clean(text: str) -> str:
    """Strip ANSI codes and collapse whitespace before asserting on CLI output."""
    return " ".join(ANSI.sub("", text).split())


def two_customer_sample() -> Sample:
    """A: 100 on + 400 off every month. B: 300 on + 600 off. Weights 1."""
    on = np.array([[100.0] * 12, [300.0] * 12])
    off = np.array([[400.0] * 12, [600.0] * 12])
    return Sample(
        customer_id=np.array([1, 2]),
        stratum=np.array([1, 2]),
        weight=np.array([1.0, 1.0]),
        ev=np.zeros(2, dtype=int),
        heat=np.zeros(2, dtype=int),
        low_income=np.zeros(2, dtype=int),
        on=on,
        off=off,
    )


def fixture_params(sigma: float = 0.0) -> Params:
    """Tiers $0.10/$0.15 at 600 kWh, $12 to $15 charge, on/off multipliers 2.0/1.0 all year."""
    return Params(
        tier1_rate=0.10,
        tier2_rate=0.15,
        population=2.0,
        marginal_costs=(0.2, 0.1, 0.2, 0.1),
        sigma_general=sigma,
        sigma_heat=sigma,
        sigma_ev=sigma,
    )


def small_sample(full: Sample) -> Sample:
    """Six real customers re-weighted to the population, for fast workbook round trips."""
    rows = np.array([0, 1, 45, 95, 96, 135])
    small = full.subset(rows)
    return Sample(
        small.customer_id,
        small.stratum,
        np.full(len(rows), 42000.0 / len(rows)),
        small.ev,
        small.heat,
        small.low_income,
        small.on,
        small.off,
    )
