# peak-rate-designer

[![CI](https://github.com/SlateGitOrg/peak-rate-designer/actions/workflows/ci.yml/badge.svg)](https://github.com/SlateGitOrg/peak-rate-designer/actions/workflows/ci.yml)

![peak-rate-designer](assets/hero.png)

peak-rate-designer designs a revenue-neutral residential time-of-use (TOU) rate for a municipal
electric utility and shows who pays more. The design lives in a live-formula Excel workbook
built with openpyxl; a numpy reference implements the same model, and `verify` recalculates
the workbook with the `formulas` engine and compares every `Determinants`, `Solve`, `Bills`
and `Impacts` cell with that reference. The rate level is solved in closed form on
load-shifted, survey-weighted billing determinants, and bill impacts are reported by
sampling stratum and customer segment. All data is synthetic.

## The problem

A utility with about 42,000 residential customers is replacing a two-tier inclining block
rate with a default TOU rate, and the council requires the new rate to be revenue neutral
for the residential class. Two things make the arithmetic less obvious than it looks:

- The analyst has a load-research sample of 150 meters, not 42,000. Class totals and bill
  impacts are only meaningful with the stratified expansion weights.
- Once the on-peak period (4-9 pm weekdays) is priced higher, customers move usage off-peak.
  A rate that is neutral on today's usage collects less after customers respond.

The tiered rate also hides a cross-subsidy. Customers under 600 kWh a month pay the low
first-tier price, so a flat-ish TOU rate with a higher customer charge raises their bills
the most, while electric-vehicle owners who charge overnight save.

## How it works

```mermaid
flowchart TD
    A["Seeded load-research sample<br/>150 customers, 4 strata, expansion weights"] --> B["Per-customer determinants<br/>monthly on/off-peak kWh"]
    B --> C["Substitution response<br/>on/off ratio scaled by price ratio^-sigma"]
    C --> D["Closed-form revenue-neutral solve<br/>x = (RR - customer charges) / sum(multiplier * kWh)"]
    D --> E["Live-formula workbook<br/>Inputs, Sample, Determinants, Solve, Bills, Impacts, Checks"]
    D --> F["Python reference<br/>numpy, weighted percentiles"]
    E --> G["Recalculate with formulas<br/>compare every cell with the reference"]
    F --> G
    G --> H["Weighted bill impacts<br/>by stratum and segment"]
```

1. `generate` builds hourly load profiles over a 2026 calendar for each customer (a base load
   with a drawn on-peak share, winter electric heat with an evening peak, overnight EV
   charging), then keeps only the monthly on-peak and off-peak kWh.
2. The current rate is $12 a month plus $0.118/kWh for the first 600 kWh a month and
   $0.149 above that; low-income customers get 20% off energy charges under both rates. The
   revenue requirement RR is the weighted class revenue under this rate.
3. The proposed rate is $15 a month plus four energy rates `x * multiplier`. The multipliers
   (2.8, 1.0, 1.6, 0.95 for summer on, summer off, winter on, winter off) are ratios of
   marginal costs. Summer is June to September.
4. Within each month the total kWh is fixed and the on/off ratio R moves as
   `R_new = R_old * (price ratio) ^ (-sigma)`, with sigma 0.10 (general), 0.15 (electric heat)
   and 0.40 (EV owners). The price ratio is the on-peak over off-peak multiplier ratio; under
   the tiered rate the two prices are equal, so the baseline ratio is 1.
5. Because the multipliers fix the price ratios before `x` is known, the post-response
   determinants do not depend on `x`, and revenue is linear in `x`:
   `x = (RR - weighted customer charges) / sum over periods of multiplier * weighted kWh`,
   with weighted kWh = `sum(weight * (1 - 0.2 * low_income) * kWh)`.
6. Rates are rounded to $0.00001/kWh; the revenue residual is reported next to its bound.

## Quick start

Python 3.12 or newer (numpy is capped below 2.6 so the seeded sample regenerates identically).

```bash
python -m venv .venv
.venv/bin/pip install -e ".[dev]"

.venv/bin/peak-rate-designer generate --seed 21     # writes data/sample.csv
.venv/bin/peak-rate-designer build --out out/tou.xlsx
.venv/bin/peak-rate-designer design
.venv/bin/peak-rate-designer impacts
.venv/bin/peak-rate-designer verify                 # recalculates the workbook; about 20 seconds
.venv/bin/pytest
```

`data/sample.csv` is committed, so `build`, `design`, `impacts` and `verify` work without
running `generate` first. `verify` exits with code 1 if any compared cell differs (dollars
within $0.01, rates within 1e-12) or any cell evaluates to an Excel error.

## Example output

`peak-rate-designer design`:

```text
Revenue-neutral TOU design (solved on after-response, sample-weighted determinants)

Revenue requirement (RR)           $  52,372,570.25
Proposed customer charges          $   7,560,000.00
x, neutral energy level                   0.1043567 $/kWh

Period             Multiplier   Rate $/kWh
Summer on-peak         2.8000      0.29220
Summer off-peak        1.0000      0.10436
Winter on-peak         1.6000      0.16697
Winter off-peak        0.9500      0.09914

Revenue at rounded rates           $  52,373,104.82
Rounding residual                  $         534.57  (bound $1,813.58)
x if designed on pre-response use         0.1027748 $/kWh
Erosion if designed on pre-response usage  $679,309.49  (1.30% of RR)
```

`peak-rate-designer impacts`:

```text
Weighted bill change, current tiered rate to TOU after load response

Percentile       P5      P25      P50      P75      P95
Change       -10.5%    -1.2%     6.2%     9.9%    12.8%

Group            Customers  Share > +10%   Mean change
Stratum 1           14,000         52.5%         10.2%
Stratum 2           13,000         22.0%          6.3%
Stratum 3            9,000          0.0%         -2.0%
Stratum 4            6,000          0.0%         -8.4%
All customers       42,000         24.3%          3.7%
EV owners            3,320          0.0%         -9.4%
Electric heat        6,300          5.6%         -0.1%
Low income           5,200         45.4%          7.4%
None of these       28,350         27.7%          5.4%

Sample estimates from 30-50 meters per stratum, with no standard error;
a stratum share near 50% on 40 meters carries a standard error of about 8 points.
```

`peak-rate-designer verify`:

```text
OK: every Determinants, Solve, Bills and Impacts cell matches the reference
```

Stratum 1 (under about 5,500 kWh a year) has the largest weighted share of bills rising more
than 10%: it loses the cheap first block and pays the higher customer charge. EV owners save
because they already use little on-peak energy and move more of it.

## Design decisions

- **Closed form instead of goal seek.** Fixing the multipliers fixes the price ratios, so the
  response does not depend on `x` and the neutral level is one division. A test checks it
  against a 200-step bisection over per-customer bills, before and after response, to 1e-12.
  The cost is that the response is driven by ratios only; it ignores the overall price level.
- **Baseline price ratio of 1.** Under the tiered rate the on-peak and off-peak marginal
  prices are the same, so the response is measured against a ratio of 1. This ignores that a
  customer's marginal tier differs by month; it is a deliberate simplification that keeps the
  solve linear.
- **A restricted formula set.** The workbook uses only SUM, SUMPRODUCT, MIN, MAX, IF, ROUND,
  INDEX and MATCH (a test parses every formula), and fewer than 2,800 formula cells. The
  tier-2 kWh and the post-response determinants are row-wise SUMPRODUCTs over the monthly
  columns, so there are no helper columns per month. The cost is long formulas.
- **The reference is independent of the workbook.** `model.py` computes everything with
  numpy; `reference.py` maps it to cell addresses; `recalc.py` recalculates the workbook with
  the `formulas` engine, which is slow (about 15 seconds for the full workbook; `verify` recalculates once). Engine
  warnings and the progress bar are suppressed inside `recalc.recalculate` only.
- **Percentiles stay in Python.** Weighted percentiles need a sort, which the formula
  whitelist does not allow. The workbook reports weighted shares and means; `impacts` prints
  the percentiles (smallest value whose cumulative weight reaches the quantile, ties broken
  by row order).
- **Rounding is reported, not hidden.** Rounded rates leave a residual that is bounded by
  `0.000005 * sum over periods of weighted kWh`; the workbook shows both numbers, and the
  bills are computed at the rounded rates.

## Testing

`pytest` runs 53 tests: the hand-computed two-customer fixture ($2,148.00 requirement,
x = 0.0827778, bills of $776.00 and $1,372.00), the response fixture (272.94 and 627.06 kWh),
closed form against bisection, the rounding bound, the erosion identity, weights, planted
patterns (EV median change negative, stratum 1 with the largest share over +10%), the formula
whitelist, a full recalculation of the workbook compared cell by cell, and the CLI. The full
suite recompiles the 2,483-formula workbook once per session; the whole suite runs in under a minute (15 to 32 s measured).

## Project layout

```text
src/peak_rate_designer/
  params.py      rate parameters, multipliers, Excel-style rounding
  sample.py      sample dataclass, strata, CSV read and write
  generator.py   seeded hourly profiles aggregated to monthly determinants
  model.py       numpy reference: response, solve, bisection, bills, impacts
  layout.py      cell addresses and the formula whitelist
  workbook.py    openpyxl builder and formula inspection
  reference.py   expected value for every checked cell
  recalc.py      recalculation with `formulas` and cell comparison
  report.py      text tables for design and impacts
  cli.py         typer commands
data/sample.csv  committed seed-21 sample
tests/           pytest suite
```

## License

MIT
