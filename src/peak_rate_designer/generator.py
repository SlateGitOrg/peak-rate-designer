"""Seeded load-research sample: hourly profiles aggregated to monthly on/off-peak kWh.

Each customer is built from up to three hourly components over a fixed 2026 calendar:
a base load whose on-peak (4-9 pm weekday) share is drawn per customer, a winter
space-heating load with an evening peak, and overnight EV charging. Only the monthly
on-peak and off-peak totals leave this module.
"""

from __future__ import annotations

import calendar
from dataclasses import dataclass

import numpy as np

from .sample import MONTHS, STRATUM_POPULATION, STRATUM_SAMPLE, Sample

YEAR = 2026
PEAK_HOURS = range(16, 21)  # 4 pm to 9 pm
# Annual kWh range per stratum (low to high).
STRATUM_KWH = ((2500.0, 5500.0), (5500.0, 9000.0), (9000.0, 14000.0), (14000.0, 22000.0))
# Customers per stratum with each flag; EV and electric heat never overlap.
EV_COUNTS = (0, 2, 6, 5)
HEAT_COUNTS = (4, 10, 5, 4)
LOW_INCOME_COUNTS = (8, 5, 3, 1)

_MONTH_FACTOR = np.array([1.10, 1.05, 0.95, 0.88, 0.90, 1.05, 1.20, 1.22, 1.08, 0.92, 0.95, 1.08])
_WEEKDAY_SHAPE = np.array(
    [0.55, 0.50, 0.48, 0.48, 0.52, 0.65, 0.95, 1.15, 1.05, 0.90, 0.85, 0.85]
    + [0.88, 0.90, 0.95, 1.05, 1.25, 1.45, 1.55, 1.50, 1.35, 1.10, 0.85, 0.65]
)
_WEEKEND_SHAPE = np.array(
    [0.58, 0.52, 0.50, 0.50, 0.52, 0.60, 0.75, 0.95, 1.15, 1.20, 1.15, 1.10]
    + [1.05, 1.00, 1.00, 1.05, 1.10, 1.20, 1.25, 1.20, 1.10, 1.00, 0.85, 0.68]
)
_HEAT_SHAPE = np.array(
    [0.30, 0.30, 0.30, 0.35, 0.50, 0.90, 1.30, 1.20, 0.80, 0.55, 0.45, 0.45]
    + [0.45, 0.50, 0.55, 0.80, 1.30, 1.70, 1.80, 1.75, 1.50, 1.20, 0.70, 0.40]
)
_HEAT_MONTH = np.array([1.0, 0.9, 0.55, 0.15, 0.0, 0.0, 0.0, 0.0, 0.0, 0.2, 0.7, 1.0])
_EV_SHAPE = np.array(
    [1.0, 1.0, 1.0, 0.9, 0.6, 0.3] + [0.0] * 11 + [0.05, 0.05, 0.05, 0.0, 0.3, 1.0, 1.0]
)


@dataclass(frozen=True)
class _Calendar:
    month_of_day: np.ndarray  # (365,) 0..11
    weekday: np.ndarray  # (365,) bool
    peak_mask: np.ndarray  # (365, 24) bool
    month_onehot: np.ndarray  # (12, 365)


def _calendar() -> _Calendar:
    months: list[int] = []
    weekday: list[bool] = []
    for month in range(1, 13):
        for day in range(1, calendar.monthrange(YEAR, month)[1] + 1):
            months.append(month - 1)
            weekday.append(calendar.weekday(YEAR, month, day) < 5)
    month_of_day = np.array(months)
    wd = np.array(weekday)
    peak = np.zeros((len(months), 24), dtype=bool)
    peak[:, list(PEAK_HOURS)] = wd[:, None]
    onehot = (month_of_day[None, :] == np.arange(MONTHS)[:, None]).astype(float)
    return _Calendar(month_of_day, wd, peak, onehot)


def _monthly(cal: _Calendar, load: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Aggregate an hourly (365, 24) load to monthly on-peak and off-peak kWh."""
    on = cal.month_onehot @ (load * cal.peak_mask).sum(axis=1)
    off = cal.month_onehot @ (load * ~cal.peak_mask).sum(axis=1)
    return on, off


def _base_load(rng: np.random.Generator, cal: _Calendar, kwh: float, on_share: float) -> np.ndarray:
    shape = np.where(cal.weekday[:, None], _WEEKDAY_SHAPE[None, :], _WEEKEND_SHAPE[None, :])
    daily = rng.lognormal(0.0, 0.12, size=(len(cal.weekday), 1))
    hourly = rng.lognormal(0.0, 0.08, size=shape.shape)
    load = _MONTH_FACTOR[cal.month_of_day][:, None] * shape * daily * hourly
    peak_total = load[cal.peak_mask].sum()
    rest_total = load[~cal.peak_mask].sum()
    boost = on_share * rest_total / ((1.0 - on_share) * peak_total)
    load = np.where(cal.peak_mask, load * boost, load)
    return load * (kwh / load.sum())


def _heat_load(rng: np.random.Generator, cal: _Calendar, kwh: float) -> np.ndarray:
    daily = rng.lognormal(0.0, 0.25, size=(len(cal.weekday), 1))
    load = _HEAT_MONTH[cal.month_of_day][:, None] * _HEAT_SHAPE[None, :] * daily
    return load * (kwh / load.sum())


def _ev_load(rng: np.random.Generator, cal: _Calendar, kwh: float) -> np.ndarray:
    plugged = (rng.random(len(cal.weekday)) < 0.65)[:, None]
    daily = rng.lognormal(0.0, 0.2, size=(len(cal.weekday), 1))
    load = plugged * daily * _EV_SHAPE[None, :]
    return load * (kwh / load.sum())


def generate_sample(seed: int = 21) -> Sample:
    """Draw the stratified sample; weights are N_h / n_h so they sum to the population."""
    rng = np.random.default_rng(seed)
    cal = _calendar()
    ids, strata, weights = [], [], []
    ev_f, heat_f, li_f, on_rows, off_rows = [], [], [], [], []
    next_id = 1
    for h, (pop, n_h) in enumerate(zip(STRATUM_POPULATION, STRATUM_SAMPLE, strict=True)):
        order = rng.permutation(n_h)
        ev_set = set(order[: EV_COUNTS[h]].tolist())
        heat_set = set(order[EV_COUNTS[h] : EV_COUNTS[h] + HEAT_COUNTS[h]].tolist())
        li_set = set(rng.permutation(n_h)[: LOW_INCOME_COUNTS[h]].tolist())
        lo, hi = STRATUM_KWH[h]
        for k in range(n_h):
            is_ev, is_heat = k in ev_set, k in heat_set
            annual = rng.uniform(lo, hi)
            ev_kwh = rng.uniform(3000.0, 4500.0) if is_ev else 0.0
            heat_kwh = annual * rng.uniform(0.22, 0.32) if is_heat else 0.0
            base_kwh = annual - ev_kwh - heat_kwh
            if is_ev:
                target = rng.uniform(0.115, 0.135)
                base_share = target * annual / base_kwh
            elif is_heat:
                base_share = rng.uniform(0.17, 0.22)
            else:
                base_share = rng.uniform(0.18, 0.30)
            load = _base_load(rng, cal, base_kwh, base_share)
            if is_heat:
                load = load + _heat_load(rng, cal, heat_kwh)
            if is_ev:
                load = load + _ev_load(rng, cal, ev_kwh)
            on, off = _monthly(cal, load)
            ids.append(next_id)
            next_id += 1
            strata.append(h + 1)
            weights.append(pop / n_h)
            ev_f.append(int(is_ev))
            heat_f.append(int(is_heat))
            li_f.append(int(k in li_set))
            on_rows.append(np.round(on, 2))
            off_rows.append(np.round(off, 2))
    return Sample(
        customer_id=np.array(ids),
        stratum=np.array(strata),
        weight=np.array(weights, dtype=float),
        ev=np.array(ev_f),
        heat=np.array(heat_f),
        low_income=np.array(li_f),
        on=np.array(on_rows),
        off=np.array(off_rows),
    )
