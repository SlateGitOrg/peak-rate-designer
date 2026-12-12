"""Command line interface: generate, build, verify, design, impacts."""

from __future__ import annotations

from pathlib import Path
from typing import Annotated

import typer

from .generator import generate_sample
from .model import bill_change, design_rate, determinants, impacts, percentile_table
from .params import Params
from .recalc import compare, error_cells, recalculate
from .reference import expected_cells
from .report import design_text, impacts_text
from .sample import Sample, read_csv, write_csv
from .workbook import build_workbook, formula_cells

app = typer.Typer(add_completion=False, no_args_is_help=True, help=__doc__)

DataOption = Annotated[Path, typer.Option("--data", help="Load-research sample CSV.")]
DEFAULT_DATA = Path("data/sample.csv")


def _load(data: Path) -> Sample:
    if not data.exists():
        typer.echo(f"{data} not found; run `peak-rate-designer generate` first.", err=True)
        raise typer.Exit(2)
    return read_csv(data)


@app.command()
def generate(
    seed: Annotated[int, typer.Option(help="Random seed.")] = 21,
    out: Annotated[Path, typer.Option(help="Where to write the sample CSV.")] = DEFAULT_DATA,
) -> None:
    """Draw the stratified load-research sample and write its monthly determinants."""
    sample = generate_sample(seed)
    write_csv(sample, out)
    typer.echo(f"Wrote {sample.n} customers (weights sum to {sample.weight.sum():,.0f}) to {out}")


@app.command()
def build(
    data: DataOption = DEFAULT_DATA,
    out: Annotated[Path, typer.Option(help="Workbook to write.")] = Path("out/tou.xlsx"),
) -> None:
    """Write the live-formula workbook."""
    sample = _load(data)
    path = build_workbook(sample, Params(), out)
    typer.echo(f"Wrote {path} with {len(formula_cells(path)):,} formula cells")


@app.command()
def verify(
    workbook: Annotated[Path, typer.Option(help="Workbook to recalculate.")] = Path("out/tou.xlsx"),
    data: DataOption = DEFAULT_DATA,
) -> None:
    """Recalculate the workbook and compare it with the Python reference."""
    sample = _load(data)
    if not workbook.exists():
        typer.echo(f"{workbook} not found; run `peak-rate-designer build` first.", err=True)
        raise typer.Exit(2)
    params = Params()
    values = recalculate(workbook)
    diffs = compare(expected_cells(sample, params)[0], values)
    errors = error_cells(values)
    for diff in diffs[:20]:
        typer.echo(str(diff))
    for sheet, cell, value in errors[:20]:
        typer.echo(f"{sheet}!{cell}: error value {value}")
    if diffs or errors:
        typer.echo(f"FAIL: {len(diffs)} differing cells, {len(errors)} error cells")
        raise typer.Exit(1)
    typer.echo("OK: every Determinants, Solve, Bills and Impacts cell matches the reference")


@app.command()
def design(data: DataOption = DEFAULT_DATA) -> None:
    """Print RR, the solved level, the four rounded rates, the residual and the erosion."""
    sample = _load(data)
    params = Params()
    typer.echo(design_text(design_rate(sample, params), params))


@app.command("impacts")
def impacts_command(data: DataOption = DEFAULT_DATA) -> None:
    """Print weighted bill-change percentiles and the stratum and segment table."""
    sample = _load(data)
    params = Params()
    det = determinants(sample, params)
    change = bill_change(sample, params, design_rate(sample, params, det), det)
    typer.echo(
        impacts_text(percentile_table(sample, change), impacts(sample, params, change), params)
    )
