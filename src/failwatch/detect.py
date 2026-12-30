"""Find cells whose share of aircraft visits has risen, and check that the rise is not one operator.

Two habits of the data make raw report counts misleading. One heavy check can send in dozens of
reports for a single aircraft, and one operator's new inspection can multiply its reports overnight.
So the unit here is an aircraft in a month, compared with all visits by the same aircraft family,
and a rise must survive taking out the operator that adds most to it.
"""
from dataclasses import dataclass

import numpy as np

from .reports import Reports

RECENT, BASE = 6, 36    # months
MIN_AIRCRAFT = 5        # different aircraft in the recent window
MIN_RATIO = 2.0
SPREAD_RATIO = 1.5      # still needed after the biggest contributor is taken out
STRENGTH = 4.0          # minus log10 of the tail chance, set on 2014 to 2017
QUIET = 12              # months a cell must be calm before it can alert again


def log_tail(x: np.ndarray, base: np.ndarray, odds: np.ndarray) -> np.ndarray:
    """log10 of P(X >= x) when the base period held `base` events and the recent window is `odds`
    times as large. Negative binomial, so a thin history gives a wide forecast."""
    from math import lgamma
    x, r = np.asarray(x, float), np.asarray(base, float) + 0.5
    lg = np.vectorize(lgamma, otypes=[float])
    p = odds / (1 + odds)
    first = lg(x + r) - lg(r) - lg(x + 1) + r * np.log1p(-p) + x * np.log(p)
    total, term, k = np.ones_like(x), np.ones_like(x), x.copy()
    for _ in range(2000):
        term = term * (k + r) / (k + 1) * p
        total += term
        k += 1
        if np.all(term < 1e-9 * total):
            break
    return np.minimum((first + np.log(total)) / np.log(10), 0.0)


def distinct(*columns: np.ndarray) -> list[np.ndarray]:
    """Distinct rows of several integer columns, packed into one key for speed."""
    sizes = [int(c.max()) + 1 if len(c) else 1 for c in columns]
    key = np.zeros(len(columns[0]), np.int64)
    for c, size in zip(columns, sizes):
        key = key * size + c
    key = np.unique(key)
    out = []
    for size in reversed(sizes):
        out.append(key % size)
        key = key // size
    return out[::-1]


@dataclass
class Counts:
    """Monthly tables. visits: aircraft-months per cell. reports: raw reports per cell."""

    visits: np.ndarray
    reports: np.ndarray
    fleet_visits: np.ndarray
    family: np.ndarray

    @staticmethod
    def build(r: Reports) -> "Counts":
        months = int(r.month.max()) + 1
        n = len(r.cells)
        reports, visits = np.zeros((n, months), np.int32), np.zeros((n, months), np.int32)
        np.add.at(reports, (r.cell, r.month), 1)
        cell, month, _ = distinct(r.cell, r.month, r.aircraft)
        np.add.at(visits, (cell, month), 1)
        family = np.array([c[0] for c in r.cells])
        fleet = np.zeros((family.max() + 1, months), np.int32)
        kind, month, _ = distinct(r.family, r.month, r.aircraft)
        np.add.at(fleet, (kind, month), 1)
        return Counts(visits, reports, fleet, family)


def span(table: np.ndarray, start: int, stop: int) -> np.ndarray:
    return table[:, max(start, 0):stop].sum(axis=1)


@dataclass
class Rise:
    cell: int
    month: int          # first month after the window, when the alert could be raised
    aircraft_visits: int
    expected: float
    ratio: float
    strength: float     # minus log10 of the tail chance
    aircraft: int
    operators: int
    ratio_without_top: float
    one_operator: bool


def scan(counts: Counts, now: int) -> tuple[np.ndarray, ...]:
    """Candidates at the start of month `now`, from data before it."""
    recent, base = span(counts.visits, now - RECENT, now), span(counts.visits, now - RECENT - BASE, now - RECENT)
    fr = span(counts.fleet_visits, now - RECENT, now)[counts.family]
    fb = span(counts.fleet_visits, now - RECENT - BASE, now - RECENT)[counts.family]
    odds = fr / np.maximum(fb, 1)
    expected = (base + 0.5) * odds
    keep = np.flatnonzero((recent >= MIN_AIRCRAFT) & (fb >= 100) & (recent >= MIN_RATIO * expected))
    if not len(keep):
        return keep, recent[keep], expected[keep], np.zeros(0)
    return keep, recent[keep], expected[keep], -log_tail(recent[keep], base[keep], odds[keep])


class Rows:
    """Quick access to one cell's visits, and to each operator's monthly visits per family."""

    def __init__(self, r: Reports):
        self.cell, self.month, self.operator, self.aircraft = distinct(r.cell, r.month, r.operator, r.aircraft)
        self.at = np.searchsorted(self.cell, np.arange(len(r.cells) + 1))
        self.operators = int(r.operator.max()) + 1
        kind, month, operator, _ = distinct(r.family, r.month, r.operator, r.aircraft)
        table = np.zeros((int(kind.max()) + 1, self.operators, int(month.max()) + 2), np.int32)
        np.add.at(table, (kind, operator, month + 1), 1)
        self.fleet = table.cumsum(axis=2)

    def spread(self, cell: int, family: int, now: int) -> tuple[int, int, float]:
        """Different aircraft, operators, and the ratio once the top contributor is out."""
        rows = slice(self.at[cell], self.at[cell + 1])
        month, operator, aircraft = self.month[rows], self.operator[rows], self.aircraft[rows]
        split = now - RECENT
        late, early = (month >= split) & (month < now), (month >= split - BASE) & (month < split)
        tally = lambda mask: np.bincount(operator[mask], minlength=self.operators).astype(float)
        new, old = tally(late), tally(early)
        fleet = self.fleet[family]
        fleet_new = fleet[:, now] - fleet[:, split]
        fleet_old = fleet[:, split] - fleet[:, max(split - BASE, 0)]
        top = int(np.argmax(new - old * fleet_new.sum() / max(fleet_old.sum(), 1)))
        rest_new, rest_old = new.sum() - new[top], old.sum() - old[top]
        rest_odds = (fleet_new.sum() - fleet_new[top]) / max(fleet_old.sum() - fleet_old[top], 1)
        ratio = rest_new / max((rest_old + 0.5) * rest_odds, 1e-9) if rest_new >= 2 else 0.0
        return len(np.unique(aircraft[late])), int((new > 0).sum()), float(ratio)


def find_rises(r: Reports, start: int, stop: int, strength: float, counts: Counts | None = None) -> list[Rise]:
    """Scan every month and report each rise once, in the month it first showed."""
    counts, rows = counts or Counts.build(r), Rows(r)
    last_seen: dict[tuple[int, bool], int] = {}
    found = []
    for now in range(start, stop):
        for cell, x, e, s in zip(*scan(counts, now)):
            if s < strength:
                continue
            cell = int(cell)
            aircraft, operators, rest = rows.spread(cell, int(counts.family[cell]), now)
            if aircraft < MIN_AIRCRAFT:
                continue
            single = rest < SPREAD_RATIO
            key = (cell, single)
            fresh = now - last_seen.get(key, -999) > QUIET
            last_seen[key] = now
            if fresh:
                found.append(Rise(cell, now, int(x), float(e), float(x / e), float(s), aircraft, operators, rest, single))
    return found


def raw_rises(counts: Counts, start: int, stop: int, strength: float) -> list[tuple[int, int, float]]:
    """The simple way: raw report counts against the cell's own past, with nothing else checked."""
    last_seen: dict[int, int] = {}
    found = []
    for now in range(start, stop):
        recent, base = span(counts.reports, now - RECENT, now), span(counts.reports, now - RECENT - BASE, now - RECENT)
        odds = RECENT / BASE
        keep = np.flatnonzero((recent >= MIN_AIRCRAFT) & (recent >= MIN_RATIO * (base + 0.5) * odds))
        s = -log_tail(recent[keep], base[keep], np.full(len(keep), odds))
        for cell, value in zip(keep[s >= strength].tolist(), s[s >= strength].tolist()):
            if now - last_seen.get(cell, -999) > QUIET:
                found.append((cell, now, value))
            last_seen[cell] = now
    return found
