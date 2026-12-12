from __future__ import annotations

import numpy as np
import pytest

from peak_rate_designer import model
from peak_rate_designer.params import Params, excel_round

from .helpers import fixture_params, two_customer_sample


def test_two_customer_fixture_revenue_requirement_and_rates():
    s, p = two_customer_sample(), fixture_params()
    det = model.determinants(s, p)
    d = model.design_rate(s, p, det)
    assert d.revenue_requirement == pytest.approx(2148.00, abs=1e-9)
    assert d.x_post == pytest.approx(0.0827778, abs=5e-8)
    assert d.rates_unrounded[0] == pytest.approx(0.1655556, abs=5e-8)
    assert d.rates[0] == pytest.approx(0.16556, abs=1e-12)


def test_two_customer_fixture_bills_and_changes():
    s, p = two_customer_sample(), fixture_params()
    det = model.determinants(s, p)
    d = model.design_rate(s, p, det)
    unrounded = model.tou_bills(s, p, det.post, d.rates_unrounded)
    assert unrounded == pytest.approx([776.00, 1372.00], abs=1e-6)
    change = unrounded / model.current_bills(s, p, det) - 1
    assert change[0] == pytest.approx(0.0430, abs=5e-5)
    assert change[1] == pytest.approx(-0.0228, abs=5e-5)


def test_response_fixture_moves_usage_and_keeps_the_total():
    on, off = model.shift_usage(np.array(300.0), np.array(600.0), 2.0, 0.2)
    assert on == pytest.approx(272.94, abs=0.005)
    assert off == pytest.approx(627.06, abs=0.005)
    assert on + off == pytest.approx(900.0, abs=1e-12)


def test_no_response_at_a_flat_price_or_zero_sigma():
    on, off = model.shift_usage(np.array(300.0), np.array(600.0), 1.0, 0.4)
    assert (on, off) == (pytest.approx(300.0), pytest.approx(600.0))
    on, off = model.shift_usage(np.array(300.0), np.array(600.0), 2.8, 0.0)
    assert (on, off) == (pytest.approx(300.0), pytest.approx(600.0))


def test_response_conserves_every_months_total(sample, params):
    on2, off2 = model.respond(sample, params)
    assert np.allclose(on2 + off2, sample.on + sample.off, rtol=0, atol=1e-9)
    assert np.all(on2 < sample.on)


def test_ev_owners_shift_more_than_general_customers(sample, params):
    det = model.determinants(sample, params)
    kept = det.post[:, [0, 2]].sum(1) / det.pre[:, [0, 2]].sum(1)
    assert kept[sample.ev == 1].mean() < kept[sample.segment_index == 0].mean()
    assert kept[sample.heat == 1].mean() < kept[sample.segment_index == 0].mean()


def test_closed_form_matches_bisection_before_and_after_response(sample, params):
    det = model.determinants(sample, params)
    d = model.design_rate(sample, params, det)
    after = model.bisect_neutral_x(sample, params, det.post, d.revenue_requirement)
    before = model.bisect_neutral_x(sample, params, det.pre, d.revenue_requirement)
    assert d.x_post == pytest.approx(after, abs=1e-12)
    assert d.x_pre == pytest.approx(before, abs=1e-12)
    assert d.x_post > d.x_pre


def test_without_response_unrounded_revenue_equals_the_requirement(sample):
    p = Params(sigma_general=0.0, sigma_heat=0.0, sigma_ev=0.0)
    det = model.determinants(sample, p)
    d = model.design_rate(sample, p, det)
    assert np.allclose(det.pre, det.post, rtol=0, atol=1e-9)
    revenue = float(sample.weight @ model.tou_bills(sample, p, det.post, d.rates_unrounded))
    assert revenue == pytest.approx(d.revenue_requirement, abs=1e-6)
    bound = sum(0.000005 * w for w in d.weighted_post)
    assert abs(d.residual) <= bound + 1e-9
    assert d.erosion == pytest.approx(0.0, abs=1e-6)


def test_rounding_residual_stays_inside_the_analytic_bound(sample, params):
    d = model.design_rate(sample, params)
    assert abs(d.residual) <= sum(0.000005 * w for w in d.weighted_post) + 1e-9
    assert d.residual_bound == pytest.approx(sum(0.000005 * w for w in d.weighted_post))
    assert abs(d.residual) > 0


def test_erosion_matches_its_closed_form(sample, params):
    det = model.determinants(sample, params)
    d = model.design_rate(sample, params, det)
    scale = sample.weight * model.discount_factor(sample, params)
    mult = np.array(params.multipliers)
    closed = d.x_pre * float(scale @ ((det.post - det.pre) @ mult))
    assert d.revenue_pre_design < d.revenue_requirement
    assert d.revenue_pre_design - d.revenue_requirement == pytest.approx(closed, abs=0.01)
    assert d.erosion == pytest.approx(-closed, abs=0.01)
    # Cross-check against revenue summed from individual bills at x_pre.
    bills = model.tou_bills(sample, params, det.post, d.x_pre * mult)
    assert float(sample.weight @ bills) == pytest.approx(d.revenue_pre_design, abs=0.01)


def test_tier_two_kwh_and_current_bill_for_a_hand_case():
    s = two_customer_sample()
    det = model.determinants(s, fixture_params())
    assert det.tier2.tolist() == [0.0, 12 * 300.0]
    assert det.total.tolist() == [6000.0, 10800.0]
    assert model.current_bills(s, fixture_params(), det).tolist() == [744.0, 1404.0]


def test_low_income_discount_applies_to_energy_only():
    s = two_customer_sample()
    s2 = type(s)(**{**s.__dict__, "low_income": np.array([1, 0])})
    p = fixture_params()
    det = model.determinants(s2, p)
    bills = model.current_bills(s2, p, det)
    assert bills[0] == pytest.approx(144 + 0.8 * 600.0)
    assert bills[1] == 1404.0


def test_multipliers_come_from_marginal_costs(params):
    assert params.multipliers == (2.8, 1.0, 1.6, 0.95)


def test_excel_round_is_half_away_from_zero():
    assert excel_round(2.5, 0) == 3.0 and excel_round(-2.5, 0) == -3.0
    assert excel_round(0.104356718, 5) == 0.10436
    assert excel_round(0.000005, 5) == 0.00001
    assert excel_round(0.0, 5) == 0.0


def test_rounded_rates_have_five_decimals(sample, params):
    d = model.design_rate(sample, params)
    assert all(abs(r * 1e5 - round(r * 1e5)) < 1e-6 for r in d.rates)
    assert d.rates[0] > d.rates[2] > d.rates[1] > d.rates[3]


def test_weighted_quantile_basics_and_stability():
    v = np.array([3.0, 1.0, 2.0, 2.0])
    w = np.array([1.0, 1.0, 1.0, 1.0])
    assert model.weighted_quantile(v, w, 0.5) == 2.0
    assert model.weighted_quantile(v, w, 1.0) == 3.0
    assert model.weighted_quantile(v, w, 0.05) == 1.0
    heavy = np.array([1.0, 1.0, 1.0, 10.0])
    assert model.weighted_quantile(v, heavy, 0.5) == 2.0
    assert model.weighted_quantile(v, heavy, 0.95) == 3.0
    assert model.weighted_quantile(np.array([1.0, 2.0]), np.array([9.0, 1.0]), 0.5) == 1.0
    assert model.weighted_quantile(np.array([1.0, 2.0]), np.array([1.0, 9.0]), 0.5) == 2.0


def test_ev_weighted_median_change_is_negative(sample, params):
    det = model.determinants(sample, params)
    change = model.bill_change(sample, params, model.design_rate(sample, params, det), det)
    ev = sample.ev == 1
    assert model.weighted_quantile(change[ev], sample.weight[ev], 0.5) < 0


def test_stratum_one_has_the_largest_share_of_bills_over_ten_percent(sample, params):
    det = model.determinants(sample, params)
    change = model.bill_change(sample, params, model.design_rate(sample, params, det), det)
    rows = {r.group: r for r in model.impacts(sample, params, change)}
    strata = [rows[f"Stratum {h}"].share_above for h in (1, 2, 3, 4)]
    assert strata[0] == max(strata) and strata[0] > 0.4
    assert strata[0] > strata[1] > strata[2]


def test_impact_rows_use_expansion_weights(sample, params):
    det = model.determinants(sample, params)
    change = model.bill_change(sample, params, model.design_rate(sample, params, det), det)
    rows = {r.group: r for r in model.impacts(sample, params, change)}
    assert rows["All customers"].customers == 42000
    assert rows["Stratum 1"].customers == 14000
    unweighted = float(np.mean(change > params.bill_threshold))
    assert rows["All customers"].share_above != pytest.approx(unweighted, abs=1e-6)
    assert rows["All customers"].share_above == pytest.approx(
        float(sample.weight @ (change > params.bill_threshold)) / 42000
    )


def test_percentiles_are_ordered(sample, params):
    det = model.determinants(sample, params)
    change = model.bill_change(sample, params, model.design_rate(sample, params, det), det)
    table = model.percentile_table(sample, change)
    assert [p for p, _ in table] == [5, 25, 50, 75, 95]
    values = [v for _, v in table]
    assert values == sorted(values)


def test_stratum_one_loses_its_tier_one_advantage(sample, params):
    det = model.determinants(sample, params)
    d = model.design_rate(sample, params, det)
    change = model.bill_change(sample, params, d, det)
    assert change[sample.stratum == 1].mean() > change[sample.stratum == 4].mean()
    assert d.revenue_requirement == pytest.approx(
        float(sample.weight @ model.current_bills(sample, params, det))
    )
