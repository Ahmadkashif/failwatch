"""Backtest on years not used to choose the settings, and pick example cells by a fixed rule."""
import json
from pathlib import Path

import numpy as np

from .backtest import AHEAD, follow_table, persistence, score
from .detect import BASE, MIN_AIRCRAFT, RECENT, STRENGTH, Counts, Rise, find_rises, raw_rises, span
from .directives import link, load_directives
from .reports import FAMILIES, Reports, load, month_name, month_of

NAMES = [name for name, _ in FAMILIES]


def window(r: Reports, counts: Counts, cell: int, now: int) -> dict:
    """Monthly counts around an alert. Only totals: no aircraft or operator is named."""
    first, last = max(0, now - RECENT - BASE), min(counts.visits.shape[1], now + 12)
    family = int(counts.family[cell])
    mine = (r.cell == cell) & (r.month >= first) & (r.month < last)
    kin = (r.family == family) & (r.month >= first) & (r.month < last)
    monthly = lambda mask: [len(set(r.aircraft[mask & (r.month == m)].tolist())) for m in range(first, last)]
    fleet_by_operator = lambda who: monthly(kin & (r.operator == who))
    late = mine & (r.month >= now - RECENT) & (r.month < now)
    fr, fb = (span(counts.fleet_visits, *s)[family] for s in ((now - RECENT, now), (first, now - RECENT)))
    gain = {}
    for who in np.unique(r.operator[late]).tolist():
        per_month = dict(zip(range(first, last), monthly(mine & (r.operator == who))))
        new = sum(v for m, v in per_month.items() if now - RECENT <= m < now)
        old = sum(v for m, v in per_month.items() if m < now - RECENT)
        gain[who] = new - old * fr / max(fb, 1)
    top = max(gain, key=gain.get)
    _, code, part, mode = r.cells[cell]
    return {"family": NAMES[family], "code": code, "part": part, "mode": mode, "alert": month_name(now),
            "first_month": month_name(first), "reports": counts.reports[cell, first:last].tolist(),
            "aircraft": counts.visits[cell, first:last].tolist(), "fleet": counts.fleet_visits[family, first:last].tolist(),
            "top_aircraft": monthly(mine & (r.operator == top)), "top_fleet": fleet_by_operator(top),
            "different_aircraft": len(set(r.aircraft[late].tolist())), "operators": len(set(r.operator[late].tolist()))}


def describe(r: Reports, x: Rise) -> dict:
    family, code, part, mode = r.cells[x.cell]
    return {"family": NAMES[family], "code": code, "part": part, "mode": mode, "month": month_name(x.month),
            "aircraft_months": x.aircraft_visits, "expected": round(x.expected, 1), "times": round(x.ratio, 1),
            "times_without_top": round(x.ratio_without_top, 1), "aircraft": x.aircraft, "operators": x.operators,
            "strength": round(x.strength, 1), "one_operator": x.one_operator}


def run(data: Path, start: str, end: str) -> tuple[dict, list[dict]]:
    r = load(data / "sdr", data / "pack.npz")
    counts = Counts.build(r)
    first, months = month_of(start + "-01"), counts.visits.shape[1]
    last = min(month_of(end + "-01"), months - RECENT)
    directives = load_directives(data / "directives")
    linked = link(directives, r.cells, NAMES)
    ahead = follow_table(linked, [d["month"] for d in directives], len(r.cells), months)

    rises = find_rises(r, first, last, STRENGTH, counts)
    wide, single = [x for x in rises if not x.one_operator], [x for x in rises if x.one_operator]
    every_raw = sorted(raw_rises(counts, first, last, STRENGTH), key=lambda x: -x[2])
    raw = every_raw[:len(wide)]
    groups = {"failwatch": [(x.cell, x.month) for x in wide], "one operator only": [(x.cell, x.month) for x in single],
              "raw report counts": [(c, m) for c, m, _ in raw]}
    # A directive needs two years to show up, so later alerts cannot be judged on it.
    whole = last if last + AHEAD <= months else months - AHEAD
    result = {"period": [month_name(first), month_name(last - 1)], "directive_period": [month_name(first), month_name(whole - 1)],
              "reports_used": len(r), "reports_read": r.skipped["read"], "skipped": r.skipped,
              "directives": len(directives), "directives_linked": len({i for v in linked.values() for i in v}),
              "went_on": {k: persistence(v, counts) for k, v in groups.items()},
              "before_directive": {k: score([a for a in v if a[1] < whole], ahead, counts) for k, v in groups.items()}}

    examples = []
    def add(kind, cell, month, **more):
        examples.append({"kind": kind, **window(r, counts, cell, month), **more})
    seen = [x for x in wide if x.month < whole and ahead[x.cell, x.month]]
    result["cases"] = []
    for x in sorted(seen, key=lambda x: -x.strength):
        d = min((directives[i] for i in linked[x.cell] if 0 <= directives[i]["month"] - x.month < AHEAD), key=lambda d: d["month"])
        result["cases"].append({**describe(r, x), "lead_months": d["month"] - x.month, "directive": d["document"],
                                "first_published": d["first"], "reason": d["reason"], "url": d["url"]})
    # Examples: the strongest raw jump of each kind, among parts reported at least five times before.
    known = {(x.cell, x.month + k): x for x in rises for k in range(-3, 4)}
    wanted = {"real rise across operators": lambda x, n: x and not x.one_operator and x.operators >= 4,
              "one operator": lambda x, n: x and x.one_operator and n >= MIN_AIRCRAFT,
              "too few aircraft": lambda x, n: n < MIN_AIRCRAFT}
    for kind, fits in wanted.items():
        for cell, month, _ in every_raw:
            if counts.reports[cell, max(0, month - RECENT - BASE):month - RECENT].sum() < 5:
                continue
            mask = (r.cell == cell) & (r.month >= month - RECENT) & (r.month < month)
            x = known.get((cell, month))
            if fits(x, len(np.unique(r.aircraft[mask]))):
                add(kind, cell, x.month if x else month)
                break
    return result, examples


def latest(data: Path, now: str | None) -> tuple[str, list[dict]]:
    r = load(data / "sdr", data / "pack.npz")
    counts = Counts.build(r)
    stop = month_of(now + "-01") if now else counts.visits.shape[1]
    if not RECENT + 12 <= stop <= counts.visits.shape[1]:
        raise ValueError(f"month must be between {month_name(RECENT + 12)} and {month_name(counts.visits.shape[1])}")
    found = find_rises(r, stop, stop + 1, STRENGTH, counts)
    return month_name(stop), [describe(r, x) for x in sorted(found, key=lambda x: -x.strength)]


def save(result: dict, examples: list[dict]) -> None:
    text = json.dumps(json.loads(json.dumps(result), parse_float=lambda v: round(float(v), 4)), indent=1)
    Path("study/results.json").write_text(text + "\n")
    Path("examples/cells.json").write_text(json.dumps(examples) + "\n")
