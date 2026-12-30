"""Rework the example counts offline, print the readings and write one self-contained page."""
import json
from importlib import resources
from pathlib import Path

from .detect import BASE, MIN_RATIO, RECENT, SPREAD_RATIO


def times(count: list[int], fleet: list[int] | None, split: int) -> float:
    """How many times the expected number the six months before the alert held."""
    new, old = sum(count[split:split + RECENT]), sum(count[:split])
    size = sum(fleet[split:split + RECENT]) / max(sum(fleet[:split]), 1) if fleet else RECENT / split
    return new / ((old + 0.5) * size) if size else 0.0


def readings(e: dict) -> dict:
    split = min(BASE, len(e["reports"]) - RECENT)
    rest = [a - b for a, b in zip(e["aircraft"], e["top_aircraft"])]
    rest_fleet = [a - b for a, b in zip(e["fleet"], e["top_fleet"])]
    return {"split": split, "raw": times(e["reports"], None, split), "aircraft_ratio": times(e["aircraft"], e["fleet"], split),
            "rest": times(rest, rest_fleet, split) if sum(rest[split:split + RECENT]) >= 2 else 0.0}


def verdict(e: dict, r: dict) -> str:
    if e["different_aircraft"] < 5 or r["aircraft_ratio"] < MIN_RATIO:
        return "too few aircraft"
    return "one operator" if r["rest"] < SPREAD_RATIO else "real rise across operators"


def run_demo() -> int:
    examples = json.loads(Path("examples/cells.json").read_text())
    results = json.loads(Path("study/results.json").read_text())
    print("Three parts whose raw report counts jumped:\n")
    for e in examples:
        r = readings(e)
        e.update(r, verdict=verdict(e, r))
        print(f"{e['family']}, {e['part'].lower()}, {e['mode']} ({e['alert']})")
        print(f"  raw reports {r['raw']:.1f}x expected, aircraft {r['aircraft_ratio']:.1f}x, without the top operator {r['rest']:.1f}x")
        print(f"  {e['different_aircraft']} different aircraft, {e['operators']} operators: {e['verdict']}")
    ours, raw = results["went_on"]["failwatch"], results["went_on"]["raw report counts"]
    d = results["before_directive"]["failwatch"]
    print(f"\nOn {results['period'][0]} to {results['period'][1]}, {ours['share']:.0%} of alerts went on for six more months, against {raw['share']:.0%} for raw counts.")
    print(f"A matching FAA directive followed {d['share']:.1%} of alerts. Chance gives {d['by_chance']:.1%}, so alerts did not foresee directives.")
    out = Path("demo/index.html")
    out.parent.mkdir(exist_ok=True)
    text = json.dumps({"examples": examples, "results": {k: v for k, v in results.items() if k != "skipped"}}, separators=(",", ":")).replace("</", "<\\/")
    out.write_text((resources.files("failwatch") / "page.html").read_text().replace("__DATA__", text))
    print(f"Wrote {out}")
    return 0
