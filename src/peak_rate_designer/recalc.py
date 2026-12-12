"""Recalculate a workbook with the ``formulas`` engine and compare it with the reference."""

from __future__ import annotations

import io
import numbers
import re
import warnings
from contextlib import redirect_stderr, redirect_stdout
from dataclasses import dataclass
from pathlib import Path

from .layout import SHEETS
from .params import Params
from .reference import Expect, expected_cells
from .sample import Sample

_DISPLAY = {name.upper(): name for name in SHEETS}
_KEY = re.compile(r"^'\[[^\]]+\]([^']+)'!([A-Z]+[0-9]+)$")


@dataclass(frozen=True)
class Difference:
    sheet: str
    cell: str
    expected: float
    actual: object

    def __str__(self) -> str:
        name = _DISPLAY.get(self.sheet, self.sheet)
        return f"{name}!{self.cell}: expected {self.expected!r}, workbook {self.actual!r}"


def recalculate(path: Path) -> dict[tuple[str, str], object]:
    """Return {(SHEET, cell): value} for every single-cell result of a full recalculation.

    The engine writes a progress bar to stderr and, on recent Python versions, emits
    SyntaxWarning/RuntimeWarning from its own modules.  Both are silenced here and
    only here, so warnings from this project's code still surface.
    """
    sink = io.StringIO()
    with warnings.catch_warnings(), redirect_stderr(sink), redirect_stdout(sink):
        warnings.simplefilter("ignore")
        import formulas

        model = formulas.ExcelModel().loads(str(path)).finish()
        solution = model.calculate()
    values: dict[tuple[str, str], object] = {}
    for key, rng in solution.items():
        match = _KEY.match(key)
        if match is None:
            continue
        values[(match.group(1), match.group(2))] = rng.value[0, 0]
    return values


def _is_number(value: object) -> bool:
    return isinstance(value, numbers.Real) and not isinstance(value, bool)


def error_cells(values: dict[tuple[str, str], object]) -> list[tuple[str, str, object]]:
    """Cells that evaluated to an Excel error (or any non-numeric where numbers belong)."""
    bad = []
    for (sheet, cell), value in values.items():
        text = str(value)
        if text.startswith("#") or type(value).__name__ == "XlError":
            bad.append((sheet, cell, value))
    return bad


def compare(
    expected: dict[tuple[str, str], Expect], actual: dict[tuple[str, str], object]
) -> list[Difference]:
    diffs = []
    for (sheet, cell), exp in expected.items():
        got = actual.get((sheet, cell))
        if got is None or not _is_number(got):
            diffs.append(Difference(sheet, cell, exp.value, got))
            continue
        if abs(float(got) - exp.value) > exp.abs_tol + exp.rel_tol * abs(exp.value):
            diffs.append(Difference(sheet, cell, exp.value, float(got)))
    return diffs


def verify_workbook(path: Path, sample: Sample, params: Params) -> list[Difference]:
    expected, _, _ = expected_cells(sample, params)
    return compare(expected, recalculate(path))
