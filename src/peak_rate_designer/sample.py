"""The load-research sample: strata, expansion weights, flags and monthly determinants."""

from __future__ import annotations

import csv
from dataclasses import dataclass
from pathlib import Path

import numpy as np

MONTHS = 12
# Stratum population counts N_h and sample sizes n_h (annual kWh strata, low to high).
STRATUM_POPULATION = (14000, 13000, 9000, 6000)
STRATUM_SAMPLE = (40, 50, 30, 30)


@dataclass(frozen=True)
class Sample:
    """One row per sampled customer; ``on`` and ``off`` are (n, 12) monthly kWh."""

    customer_id: np.ndarray
    stratum: np.ndarray
    weight: np.ndarray
    ev: np.ndarray
    heat: np.ndarray
    low_income: np.ndarray
    on: np.ndarray
    off: np.ndarray

    @property
    def n(self) -> int:
        return int(self.customer_id.shape[0])

    @property
    def segment_index(self) -> np.ndarray:
        """0 General, 1 Electric heat, 2 EV owner (EV takes precedence)."""
        return np.where(self.ev == 1, 2, np.where(self.heat == 1, 1, 0))

    def subset(self, rows: np.ndarray | slice) -> Sample:
        return Sample(*(getattr(self, f)[rows] for f in _FIELDS))


_FIELDS = ("customer_id", "stratum", "weight", "ev", "heat", "low_income", "on", "off")


def csv_header() -> list[str]:
    head = ["customer_id", "stratum", "weight", "ev_owner", "electric_heat", "low_income"]
    return head + [f"on_{m:02d}" for m in range(1, 13)] + [f"off_{m:02d}" for m in range(1, 13)]


def write_csv(sample: Sample, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle, lineterminator="\n")
        writer.writerow(csv_header())
        for i in range(sample.n):
            row: list[object] = [
                int(sample.customer_id[i]),
                int(sample.stratum[i]),
                f"{sample.weight[i]:.10g}",
                int(sample.ev[i]),
                int(sample.heat[i]),
                int(sample.low_income[i]),
            ]
            row += [f"{v:.2f}" for v in sample.on[i]]
            row += [f"{v:.2f}" for v in sample.off[i]]
            writer.writerow(row)


def read_csv(path: Path) -> Sample:
    with Path(path).open(newline="", encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))
    if not rows:
        raise ValueError(f"{path} holds no customers")

    def ints(name: str) -> np.ndarray:
        return np.array([int(r[name]) for r in rows], dtype=int)

    return Sample(
        customer_id=ints("customer_id"),
        stratum=ints("stratum"),
        weight=np.array([float(r["weight"]) for r in rows]),
        ev=ints("ev_owner"),
        heat=ints("electric_heat"),
        low_income=ints("low_income"),
        on=np.array([[float(r[f"on_{m:02d}"]) for m in range(1, 13)] for r in rows]),
        off=np.array([[float(r[f"off_{m:02d}"]) for m in range(1, 13)] for r in rows]),
    )
