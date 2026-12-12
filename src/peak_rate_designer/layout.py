"""Cell addresses shared by the workbook builder and the reference cell map."""

from __future__ import annotations

from openpyxl.utils import get_column_letter

SHEETS = ("Inputs", "Sample", "Determinants", "Solve", "Bills", "Impacts", "Checks")
FORMULA_WHITELIST = frozenset({"SUM", "SUMPRODUCT", "MIN", "MAX", "IF", "ROUND", "INDEX", "MATCH"})

# Inputs: scalar parameters in column B.
INP = {
    "cc_current": "Inputs!$B$2",
    "block": "Inputs!$B$3",
    "tier1": "Inputs!$B$4",
    "tier2": "Inputs!$B$5",
    "li_discount": "Inputs!$B$6",
    "cc_new": "Inputs!$B$7",
    "decimals": "Inputs!$B$8",
    "months": "Inputs!$B$9",
    "threshold": "Inputs!$B$10",
    "population": "Inputs!$B$11",
}
INPUT_ROWS = {
    "cc_current": 2,
    "block": 3,
    "tier1": 4,
    "tier2": 5,
    "li_discount": 6,
    "cc_new": 7,
    "decimals": 8,
    "months": 9,
    "threshold": 10,
    "population": 11,
}
PERIOD_ROWS = (14, 15, 16, 17)  # marginal cost in B, multiplier in C
SIGMA_ROWS = (20, 21, 22)  # sigma in B, summer gain in C, winter gain in D

# Sample columns (1-based): id, stratum, weight, ev, heat, low income, 12 on, 12 off.
SAMPLE_COLS = {"id": 1, "stratum": 2, "weight": 3, "ev": 4, "heat": 5, "li": 6}
ON_FIRST = 7
OFF_FIRST = 19


def col(index: int) -> str:
    return get_column_letter(index)


def on_col(month: int) -> str:
    return col(ON_FIRST + month - 1)


def off_col(month: int) -> str:
    return col(OFF_FIRST + month - 1)


# Determinants columns.
DET = {
    "id": "A",
    "segment": "B",
    "total": "C",
    "tier2": "D",
    "pre": ("E", "F", "G", "H"),
    "post": ("I", "J", "K", "L"),
}
# Bills columns.
BILLS = {"id": "A", "current": "B", "pre": "C", "post": "D", "change": "E", "flag": "F"}

# Solve cells.
SOLVE = {
    "customers": "B2",
    "rr": "B3",
    "cc_revenue": "B4",
    "sum_pre": "B13",
    "sum_post": "B14",
    "x_post": "B15",
    "x_pre": "B16",
    "revenue_rounded": "B17",
    "residual": "B18",
    "bound": "B19",
    "revenue_pre_design": "B20",
    "erosion": "B21",
    "erosion_share": "B22",
}
SOLVE_PERIOD_ROWS = (7, 8, 9, 10)  # B multiplier, C pre kWh, D post kWh, E rate, F rounded rate
SOLVE_TOTAL_ROW = 11

IMPACT_FIRST_ROW = 2
CHECK_ROWS = (2, 3, 4, 5, 6)
CHECK_ALL = "C7"
