from __future__ import annotations

import numpy as np

from peak_rate_designer import generator
from peak_rate_designer.generator import STRATUM_KWH, generate_sample
from peak_rate_designer.sample import (
    STRATUM_POPULATION,
    STRATUM_SAMPLE,
    read_csv,
    write_csv,
)

from .conftest import ROOT


def test_weights_sum_to_population(sample):
    assert sample.weight.sum() == 42000
    assert sample.n == 150


def test_each_stratum_weights_sum_to_its_population(sample):
    for h, (pop, n_h) in enumerate(zip(STRATUM_POPULATION, STRATUM_SAMPLE, strict=True), start=1):
        in_h = sample.stratum == h
        assert in_h.sum() == n_h
        assert np.isclose(sample.weight[in_h].sum(), pop, rtol=0, atol=1e-9)


def test_annual_usage_stays_inside_each_stratum_range(sample):
    annual = (sample.on + sample.off).sum(axis=1)
    for h, (lo, hi) in enumerate(STRATUM_KWH, start=1):
        in_h = annual[sample.stratum == h]
        assert in_h.min() >= lo - 1.0
        assert in_h.max() <= hi + 1.0
    assert annual.min() >= 2500 - 1 and annual.max() <= 22000 + 1


def test_on_peak_share_of_ordinary_customers(sample):
    share = sample.on.sum(axis=1) / (sample.on + sample.off).sum(axis=1)
    plain = (sample.ev == 0) & (sample.heat == 0)
    assert 0.17 <= share[plain].min() and share[plain].max() <= 0.31
    heat = share[sample.heat == 1]
    assert 0.18 <= heat.min() and heat.max() <= 0.30


def test_ev_owners_charge_off_peak(sample):
    share = sample.on.sum(axis=1) / (sample.on + sample.off).sum(axis=1)
    ev = share[sample.ev == 1]
    assert 0.11 <= ev.mean() <= 0.14
    assert ev.max() < share[(sample.ev == 0) & (sample.heat == 0)].mean()


def test_flag_prevalence_is_close_to_the_target(sample):
    pop = sample.weight.sum()
    assert abs((sample.weight * sample.ev).sum() / pop - 0.08) < 0.01
    assert abs((sample.weight * sample.heat).sum() / pop - 0.15) < 0.01
    assert abs((sample.weight * sample.low_income).sum() / pop - 0.12) < 0.015
    assert not np.any((sample.ev == 1) & (sample.heat == 1))


def test_ev_owners_sit_in_higher_strata(sample):
    assert not np.any((sample.ev == 1) & (sample.stratum == 1))


def test_generation_is_deterministic_and_seed_dependent():
    a, b, c = generate_sample(21), generate_sample(21), generate_sample(22)
    assert np.array_equal(a.on, b.on) and np.array_equal(a.ev, b.ev)
    assert not np.array_equal(a.on, c.on)


def test_committed_csv_matches_a_fresh_seed_21_run(sample):
    # Depends on NumPy's Generator stream and float rounding; pyproject caps numpy below 2.6
    # for that reason. atol absorbs a one-cent rounding flip only, not a changed stream.
    fresh = generate_sample(21)
    assert np.array_equal(fresh.stratum, sample.stratum)
    assert np.array_equal(fresh.ev, sample.ev)
    assert np.allclose(fresh.on, sample.on, atol=0.011)
    assert np.allclose(fresh.off, sample.off, atol=0.011)


def test_csv_round_trip(tmp_path, sample):
    write_csv(sample, tmp_path / "s.csv")
    back = read_csv(tmp_path / "s.csv")
    assert np.array_equal(back.on, sample.on) and np.array_equal(back.weight, sample.weight)
    assert (ROOT / "data" / "sample.csv").read_text().startswith("customer_id,stratum,weight")


def test_peak_window_is_four_to_nine_pm_on_weekdays():
    cal = generator._calendar()
    thursday = cal.peak_mask[0]  # 1 January 2026
    assert thursday.sum() == 5 and list(np.flatnonzero(thursday)) == [16, 17, 18, 19, 20]
    saturday = cal.peak_mask[2]  # 3 January 2026
    assert saturday.sum() == 0


def test_monthly_aggregation_of_a_flat_load():
    cal = generator._calendar()
    on, off = generator._monthly(cal, np.ones((365, 24)))
    # January 2026 has 22 weekdays and 31 days.
    assert on[0] == 22 * 5 and off[0] == 31 * 24 - 22 * 5
    assert on.sum() + off.sum() == 365 * 24
