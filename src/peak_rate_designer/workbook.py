"""Build the live-formula workbook."""

from __future__ import annotations

import re
from pathlib import Path

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.worksheet.worksheet import Worksheet

from . import layout as L
from .model import group_masks
from .params import PERIODS, SEGMENTS, SUMMER_MONTHS, Params
from .sample import MONTHS, Sample

HEADER_FONT = Font(bold=True, color="FFFFFF")
HEADER_FILL = PatternFill("solid", fgColor="1F4E78")
INPUT_FONT = Font(color="0000FF")


def _header(ws: Worksheet, row: int, labels: list[str]) -> None:
    for i, text in enumerate(labels, start=1):
        cell = ws.cell(row=row, column=i, value=text)
        cell.font = HEADER_FONT
        cell.fill = HEADER_FILL
        cell.alignment = Alignment(horizontal="center", wrap_text=True)


def _widths(ws: Worksheet, widths: dict[str, float]) -> None:
    for letter, width in widths.items():
        ws.column_dimensions[letter].width = width


def _range(sheet: str, column: str, last: int, absolute: bool = True) -> str:
    return (
        f"{sheet}!${column}$2:${column}${last}" if absolute else f"{sheet}!{column}2:{column}{last}"
    )


def _season_ranges() -> dict[str, list[tuple[str, str]]]:
    """Column spans of Sample for summer and winter on/off months."""
    months = range(1, MONTHS + 1)
    summer = [m for m in months if m in SUMMER_MONTHS]
    winter = [m for m in months if m not in SUMMER_MONTHS]

    def spans(ms: list[int], colfn) -> list[tuple[str, str]]:
        out: list[tuple[str, str]] = []
        start = prev = ms[0]
        for m in ms[1:]:
            if m != prev + 1:
                out.append((colfn(start), colfn(prev)))
                start = m
            prev = m
        out.append((colfn(start), colfn(prev)))
        return out

    return {
        "on_summer": spans(summer, L.on_col),
        "off_summer": spans(summer, L.off_col),
        "on_winter": spans(winter, L.on_col),
        "off_winter": spans(winter, L.off_col),
    }


def _write_inputs(ws: Worksheet, params: Params) -> None:
    ws.title = "Inputs"
    _header(ws, 1, ["Parameter", "Value", "Note"])
    rows = [
        ("cc_current", "Current customer charge ($/month)", params.customer_charge_current, ""),
        ("block", "Tier 1 block limit (kWh/month)", params.block_limit, "Inclining block"),
        ("tier1", "Tier 1 energy rate ($/kWh)", params.tier1_rate, ""),
        ("tier2", "Tier 2 energy rate ($/kWh)", params.tier2_rate, ""),
        ("li_discount", "Low-income discount on energy", params.low_income_discount, "Both rates"),
        ("cc_new", "Proposed customer charge ($/month)", params.customer_charge_new, ""),
        ("decimals", "Rate rounding (decimal places)", params.rate_decimals, "$0.00001/kWh"),
        ("months", "Months per year", 12, ""),
        ("threshold", "Bill-increase threshold", params.bill_threshold, "Flag bills above"),
        ("population", "Residential customers (population)", params.population, "Sum of weights"),
    ]
    for key, label, value, note in rows:
        r = L.INPUT_ROWS[key]
        ws.cell(row=r, column=1, value=label)
        cell = ws.cell(row=r, column=2, value=value)
        cell.font = INPUT_FONT
        ws.cell(row=r, column=3, value=note)
    _header(ws, 13, ["Period", "Marginal cost ($/kWh)", "Multiplier"])
    base = L.PERIOD_ROWS[1]
    for name, r, cost in zip(PERIODS, L.PERIOD_ROWS, params.marginal_costs, strict=True):
        ws.cell(row=r, column=1, value=name)
        ws.cell(row=r, column=2, value=cost).font = INPUT_FONT
        ws.cell(row=r, column=3, value=f"=ROUND(B{r}/$B${base},4)")
    _header(ws, 19, ["Segment", "Sigma", "Summer on/off gain", "Winter on/off gain"])
    on_s, off_s, on_w, off_w = L.PERIOD_ROWS
    for name, r, sigma in zip(SEGMENTS, L.SIGMA_ROWS, params.sigmas, strict=True):
        ws.cell(row=r, column=1, value=name)
        ws.cell(row=r, column=2, value=sigma).font = INPUT_FONT
        ws.cell(row=r, column=3, value=f"=(C${on_s}/C${off_s})^(-B{r})")
        ws.cell(row=r, column=4, value=f"=(C${on_w}/C${off_w})^(-B{r})")
    ws["A24"] = (
        "Gain = (on-peak / off-peak price ratio) ^ (-sigma); it scales the on/off kWh ratio."
    )
    ws["A25"] = "Summer is June to September. Blue values are inputs."
    _widths(ws, {"A": 38, "B": 22, "C": 22, "D": 22})


def _write_sample(ws: Worksheet, sample: Sample) -> None:
    ws.title = "Sample"
    head = ["customer", "stratum", "weight", "ev_owner", "electric_heat", "low_income"]
    head += [f"on_{m:02d}" for m in range(1, 13)] + [f"off_{m:02d}" for m in range(1, 13)]
    _header(ws, 1, head)
    for i in range(sample.n):
        r = i + 2
        values = [
            int(sample.customer_id[i]),
            int(sample.stratum[i]),
            float(sample.weight[i]),
            int(sample.ev[i]),
            int(sample.heat[i]),
            int(sample.low_income[i]),
            *[float(v) for v in sample.on[i]],
            *[float(v) for v in sample.off[i]],
        ]
        for c, v in enumerate(values, start=1):
            ws.cell(row=r, column=c, value=v)
    ws.freeze_panes = "G2"


def _write_determinants(ws: Worksheet, sample: Sample) -> None:
    ws.title = "Determinants"
    _header(
        ws,
        1,
        ["customer", "segment", "kWh total", "tier 2 kWh"]
        + [f"{p} before" for p in PERIODS]
        + [f"{p} after" for p in PERIODS],
    )
    sp = _season_ranges()
    for i in range(sample.n):
        r = i + 2
        S = "Sample"
        ws[f"A{r}"] = int(sample.customer_id[i])
        ws[f"B{r}"] = f"=IF({S}!D{r}=1,3,IF({S}!E{r}=1,2,1))"
        ws[f"C{r}"] = f"=SUM({S}!{L.on_col(1)}{r}:{L.off_col(12)}{r})"
        month = f"({S}!{L.on_col(1)}{r}:{L.on_col(12)}{r}+{S}!{L.off_col(1)}{r}:{L.off_col(12)}{r})"
        ws[f"D{r}"] = f"=SUMPRODUCT(({month}>{L.INP['block']})*({month}-{L.INP['block']}))"
        for key, dst in zip(
            ("on_summer", "off_summer", "on_winter", "off_winter"), L.DET["pre"], strict=True
        ):
            ws[f"{dst}{r}"] = "=" + "+".join(f"SUM({S}!{a}{r}:{b}{r})" for a, b in sp[key])
        gains = {
            "summer": f"INDEX(Inputs!$C${L.SIGMA_ROWS[0]}:$C${L.SIGMA_ROWS[-1]},$B{r})",
            "winter": f"INDEX(Inputs!$D${L.SIGMA_ROWS[0]}:$D${L.SIGMA_ROWS[-1]},$B{r})",
        }
        for season, dst_on, dst_off, pre_on, pre_off in (
            ("summer", L.DET["post"][0], L.DET["post"][1], L.DET["pre"][0], L.DET["pre"][1]),
            ("winter", L.DET["post"][2], L.DET["post"][3], L.DET["pre"][2], L.DET["pre"][3]),
        ):
            g = gains[season]
            terms = []
            for (oa, ob), (fa, fb) in zip(sp[f"on_{season}"], sp[f"off_{season}"], strict=True):
                on = f"{S}!{oa}{r}:{ob}{r}"
                off = f"{S}!{fa}{r}:{fb}{r}"
                terms.append(f"SUMPRODUCT(({on}+{off})*{g}*{on}/({off}+{g}*{on}))")
            ws[f"{dst_on}{r}"] = "=" + "+".join(terms)
            ws[f"{dst_off}{r}"] = f"={pre_on}{r}+{pre_off}{r}-{dst_on}{r}"
    ws.freeze_panes = "C2"
    _widths(ws, {c: 15 for c in "ABCDEFGHIJKL"})


def _write_bills(ws: Worksheet, sample: Sample) -> None:
    ws.title = "Bills"
    _header(
        ws,
        1,
        ["customer", "Current bill", "TOU before response", "TOU after response", "Change", "Over"],
    )
    rates = [f"Solve!$F${r}" for r in L.SOLVE_PERIOD_ROWS]
    for i in range(sample.n):
        r = i + 2
        disc = f"(1-{L.INP['li_discount']}*Sample!$F{r})"
        ws[f"A{r}"] = int(sample.customer_id[i])
        ws[f"B{r}"] = (
            f"={L.INP['cc_current']}*{L.INP['months']}+{disc}*({L.INP['tier1']}"
            f"*(Determinants!C{r}-Determinants!D{r})+{L.INP['tier2']}*Determinants!D{r})"
        )
        for dst, cols in (("C", L.DET["pre"]), ("D", L.DET["post"])):
            energy = "+".join(
                f"{rate}*Determinants!{c}{r}" for rate, c in zip(rates, cols, strict=True)
            )
            ws[f"{dst}{r}"] = f"={L.INP['cc_new']}*{L.INP['months']}+{disc}*({energy})"
        ws[f"E{r}"] = f"=D{r}/B{r}-1"
        ws[f"F{r}"] = f"=IF(E{r}>{L.INP['threshold']},1,0)"
        for c in "BCD":
            ws[f"{c}{r}"].number_format = "$#,##0.00"
        ws[f"E{r}"].number_format = "0.00%"
    ws.freeze_panes = "B2"
    _widths(ws, {c: 18 for c in "ABCDEF"})


def _write_solve(ws: Worksheet, sample: Sample) -> None:
    ws.title = "Solve"
    last = sample.n + 1
    w = _range("Sample", "C", last)
    disc = f"(1-{L.INP['li_discount']}*{_range('Sample', 'F', last)})"
    _header(ws, 1, ["Item", "Value", "Note"])
    ws["A2"], ws["B2"] = "Weighted customers", f"=SUM({w})"
    ws["A3"] = "Revenue requirement (weighted current-rate revenue)"
    ws["B3"] = f"=SUMPRODUCT({w},{_range('Bills', 'B', last)})"
    ws["A4"], ws["B4"] = (
        "Proposed customer-charge revenue",
        f"=B2*{L.INP['cc_new']}*{L.INP['months']}",
    )
    _header(
        ws,
        6,
        [
            "Period",
            "Multiplier",
            "Weighted kWh before",
            "Weighted kWh after",
            "Rate",
            "Rounded rate",
        ],
    )
    for k, r in enumerate(L.SOLVE_PERIOD_ROWS):
        ws[f"A{r}"] = PERIODS[k]
        ws[f"B{r}"] = f"=Inputs!C{L.PERIOD_ROWS[k]}"
        pre = _range("Determinants", L.DET["pre"][k], last)
        post = _range("Determinants", L.DET["post"][k], last)
        ws[f"C{r}"] = f"=SUMPRODUCT({w},{disc},{pre})"
        ws[f"D{r}"] = f"=SUMPRODUCT({w},{disc},{post})"
        ws[f"E{r}"] = f"=$B$15*B{r}"
        ws[f"F{r}"] = f"=ROUND(E{r},{L.INP['decimals']})"
        ws[f"E{r}"].number_format = "0.0000000"
        ws[f"F{r}"].number_format = "0.00000"
    first, lastp = L.SOLVE_PERIOD_ROWS[0], L.SOLVE_PERIOD_ROWS[-1]
    ws["A11"] = "Total"
    ws["C11"] = f"=SUM(C{first}:C{lastp})"
    ws["D11"] = f"=SUM(D{first}:D{lastp})"
    rows = [
        (
            13,
            "Sum of multiplier x weighted kWh, before response",
            f"=SUMPRODUCT(B{first}:B{lastp},C{first}:C{lastp})",
        ),
        (
            14,
            "Sum of multiplier x weighted kWh, after response",
            f"=SUMPRODUCT(B{first}:B{lastp},D{first}:D{lastp})",
        ),
        (15, "x: neutral energy level on after-response usage", "=(B3-B4)/B14"),
        (16, "x if designed on before-response usage", "=(B3-B4)/B13"),
        (
            17,
            "Revenue at rounded rates, after response",
            f"=B4+SUMPRODUCT(F{first}:F{lastp},D{first}:D{lastp})",
        ),
        (18, "Rounding residual (revenue minus requirement)", "=B17-B3"),
        (19, "Analytic bound on the residual", f"=0.5*10^(-{L.INP['decimals']})*D11"),
        (20, "Revenue if designed on before-response usage", "=B4+B16*B14"),
        (21, "Erosion (requirement minus that revenue)", "=B3-B20"),
        (22, "Erosion as a share of the requirement", "=B21/B3"),
    ]
    for r, label, formula in rows:
        ws[f"A{r}"], ws[f"B{r}"] = label, formula
    for r in (3, 4, 17, 18, 19, 20, 21):
        ws[f"B{r}"].number_format = "$#,##0.00"
    ws["B22"].number_format = "0.00%"
    ws["B15"].number_format = ws["B16"].number_format = "0.0000000"
    _widths(ws, {"A": 52, "B": 20, "C": 22, "D": 22, "E": 14, "F": 14})


def _impact_mask(name: str, cols: dict[str, str], strata: str) -> str:
    """Worksheet array factor selecting an impact group ('' means every customer)."""
    fixed = {
        "All customers": "",
        "EV owners": f"*{cols['ev']}",
        "Electric heat": f"*{cols['heat']}",
        "Low income": f"*{cols['li']}",
        "None of these": f"*(1-{cols['ev']})*(1-{cols['heat']})*(1-{cols['li']})",
    }
    if name in fixed:
        return fixed[name]
    return f"*({strata}={name.split()[-1]})"


def _write_impacts(ws: Worksheet, sample: Sample) -> None:
    ws.title = "Impacts"
    last = sample.n + 1
    _header(ws, 1, ["Group", "Weighted customers", "Share of bills over threshold", "Mean change"])
    w = _range("Sample", "C", last)
    cols = {
        "ev": _range("Sample", "D", last),
        "heat": _range("Sample", "E", last),
        "li": _range("Sample", "F", last),
    }
    strata = _range("Sample", "B", last)
    flag = _range("Bills", "F", last)
    change = _range("Bills", "E", last)
    for k, (name, _) in enumerate(group_masks(sample)):
        r = L.IMPACT_FIRST_ROW + k
        mask = _impact_mask(name, cols, strata)
        ws[f"A{r}"] = name
        ws[f"B{r}"] = f"=SUMPRODUCT({w}{mask})"
        ws[f"C{r}"] = f"=IF(B{r}=0,0,SUMPRODUCT({w}{mask}*{flag})/B{r})"
        ws[f"D{r}"] = f"=IF(B{r}=0,0,SUMPRODUCT({w}{mask}*{change})/B{r})"
        ws[f"C{r}"].number_format = ws[f"D{r}"].number_format = "0.0%"
        ws[f"B{r}"].number_format = "#,##0"
    _widths(ws, {"A": 22, "B": 20, "C": 28, "D": 16})


def _write_checks(ws: Worksheet, sample: Sample) -> None:
    ws.title = "Checks"
    last = sample.n + 1
    w = _range("Sample", "C", last)
    det = lambda c: _range("Determinants", c, last)  # noqa: E731
    pre = "+".join(det(c) for c in L.DET["pre"])
    post = "+".join(det(c) for c in L.DET["post"])
    _header(ws, 1, ["Check", "Difference", "Pass (1 = yes)"])
    last_group = L.IMPACT_FIRST_ROW + 3
    checks = [
        ("Weights sum to the population", f"=Solve!B2-{L.INP['population']}", 0.000001),
        (
            "Bill roll-up equals revenue at rounded rates",
            f"=SUMPRODUCT({w},{_range('Bills', 'D', last)})-Solve!B17",
            0.01,
        ),
        ("Rounding residual within its bound", "=Solve!B19-MAX(Solve!B18,-Solve!B18)", None),
        ("Response conserves weighted kWh", f"=SUMPRODUCT({w},{post}-({pre}))", 0.001),
        (
            "Strata partition the weights",
            f"=SUM(Impacts!B{L.IMPACT_FIRST_ROW}:B{last_group})-Solve!B2",
            0.000001,
        ),
    ]
    for r, (label, formula, tol) in zip(L.CHECK_ROWS, checks, strict=True):
        ws[f"A{r}"], ws[f"B{r}"] = label, formula
        if tol is None:
            ws[f"C{r}"] = f"=IF(B{r}>=0,1,0)"
        else:
            ws[f"C{r}"] = f"=IF(MAX(B{r},-B{r})<{tol},1,0)"
    ws["A7"], ws["C7"] = "All checks pass", "=MIN(C2:C6)"
    _widths(ws, {"A": 48, "B": 18, "C": 16})


def build_workbook(sample: Sample, params: Params, path: Path) -> Path:
    if SUMMER_MONTHS != (6, 7, 8, 9):
        raise ValueError("the workbook layout is fixed to June-September summers")
    wb = Workbook()
    inputs = wb.active
    _write_inputs(inputs, params)
    _write_sample(wb.create_sheet(), sample)
    for write in (_write_determinants, _write_solve, _write_bills, _write_impacts, _write_checks):
        write(wb.create_sheet(), sample)
    wb.calculation.fullCalcOnLoad = True
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    wb.save(path)
    return path


_FUNCTION = re.compile(r"(?<![A-Za-z0-9_.])([A-Z][A-Z0-9.]*)\(")


def formula_cells(path: Path) -> list[tuple[str, str, str]]:
    """Every formula in the workbook as (sheet, coordinate, text)."""
    wb = load_workbook(path)
    out = []
    for ws in wb.worksheets:
        for row in ws.iter_rows():
            for cell in row:
                if isinstance(cell.value, str) and cell.value.startswith("="):
                    out.append((ws.title, cell.coordinate, cell.value))
    return out


def functions_used(path: Path) -> set[str]:
    return {name for _, _, text in formula_cells(path) for name in _FUNCTION.findall(text)}
