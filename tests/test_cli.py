from __future__ import annotations

import pytest
from openpyxl import load_workbook
from typer.testing import CliRunner

from peak_rate_designer.cli import app
from peak_rate_designer.sample import write_csv

from .conftest import ROOT
from .helpers import clean, small_sample

runner = CliRunner()
DATA = ROOT / "data" / "sample.csv"


def test_generate_writes_the_seeded_sample(tmp_path):
    out = tmp_path / "s.csv"
    result = runner.invoke(app, ["generate", "--seed", "21", "--out", str(out)])
    assert result.exit_code == 0
    assert "Wrote 150 customers (weights sum to 42,000)" in clean(result.output)
    assert out.read_text().count("\n") == 151


def test_design_prints_the_requirement_rates_residual_and_erosion():
    result = runner.invoke(app, ["design", "--data", str(DATA)])
    text = clean(result.output)
    assert result.exit_code == 0
    assert "Revenue requirement (RR) $ 52,372,570.25" in text
    for name in ("Summer on-peak 2.8000 0.29220", "Winter off-peak 0.9500 0.09914"):
        assert name in text
    assert "Rounding residual $ 534.57 (bound $1,813.58)" in text
    assert "Erosion if designed on pre-response usage $679,309.49 (1.30% of RR)" in text


def test_impacts_prints_percentiles_and_the_segment_table():
    result = runner.invoke(app, ["impacts", "--data", str(DATA)])
    text = clean(result.output)
    assert result.exit_code == 0
    assert "Percentile P5 P25 P50 P75 P95" in text
    assert "Stratum 1 14,000 52.5% 10.2%" in text
    assert "EV owners 3,320 0.0% -9.4%" in text
    assert "standard error of about 8 points" in text


def test_commands_fail_cleanly_without_data(tmp_path):
    result = runner.invoke(app, ["design", "--data", str(tmp_path / "missing.csv")])
    assert result.exit_code == 2


@pytest.fixture(scope="module")
def small_files(sample, tmp_path_factory):
    folder = tmp_path_factory.mktemp("cli")
    data = folder / "small.csv"
    write_csv(small_sample(sample), data)
    book = folder / "small.xlsx"
    result = runner.invoke(app, ["build", "--data", str(data), "--out", str(book)])
    assert result.exit_code == 0 and "formula cells" in clean(result.output)
    return data, book


def test_verify_passes_on_a_fresh_workbook(small_files):
    data, book = small_files
    result = runner.invoke(app, ["verify", "--data", str(data), "--workbook", str(book)])
    assert result.exit_code == 0, result.output
    assert "OK: every Determinants, Solve, Bills and Impacts cell matches" in clean(result.output)


def test_verify_exits_one_when_a_cell_is_altered(small_files, tmp_path):
    data, book = small_files
    wb = load_workbook(book)
    wb["Solve"]["F7"] = 0.3
    altered = tmp_path / "altered.xlsx"
    wb.save(altered)
    result = runner.invoke(app, ["verify", "--data", str(data), "--workbook", str(altered)])
    text = clean(result.output)
    assert result.exit_code == 1
    assert "FAIL:" in text and "Solve!F7" in text
