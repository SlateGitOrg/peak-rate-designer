from __future__ import annotations

from pathlib import Path

import pytest

from peak_rate_designer.params import Params
from peak_rate_designer.recalc import recalculate
from peak_rate_designer.reference import expected_cells
from peak_rate_designer.sample import Sample, read_csv
from peak_rate_designer.workbook import build_workbook

ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture(scope="session")
def params() -> Params:
    return Params()


@pytest.fixture(scope="session")
def sample() -> Sample:
    return read_csv(ROOT / "data" / "sample.csv")


@pytest.fixture(scope="session")
def workbook_path(tmp_path_factory, sample, params) -> Path:
    return build_workbook(sample, params, tmp_path_factory.mktemp("book") / "tou.xlsx")


@pytest.fixture(scope="session")
def recalculated(workbook_path) -> dict:
    """The full workbook, compiled and recalculated once for the whole session."""
    return recalculate(workbook_path)


@pytest.fixture(scope="session")
def expected(sample, params):
    return expected_cells(sample, params)
