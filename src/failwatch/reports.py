"""Read the FAA's yearly report files into small integer arrays.

A cell is an aircraft family, a four digit system code (JASC), a part name and a failure mode.
Time is the month the report was submitted, because that is when anyone could have seen it.
"""
import csv
import re
from dataclasses import dataclass
from pathlib import Path

import numpy as np

FIRST_YEAR = 2010
NO_PART = {"", "NONE", "UNKNOWN", "UNK", "N A", "NA"}
RULES = 4          # raise this when the cleaning rules change, so old caches are dropped
MAX_DELAY = 12  # months; older faults sent in late as a batch say nothing about now

# (family, make, model pattern) on the file's own spelling, for example BOEING 7377H4 or CNDAIR CL6002B19
FAMILIES = [
    ("Boeing 717", r"717"), ("Boeing 727", r"727"),
    ("Boeing 737 Classic", r"737[345]"), ("Boeing 737 MAX", r"737(MAX|[789]$|10$|[789]MAX|8200)"), ("Boeing 737 NG", r"737[6789]"),
    ("Boeing 747", r"747"), ("Boeing 757", r"757"), ("Boeing 767", r"767"), ("Boeing 777", r"777"), ("Boeing 787", r"787"),
    ("Airbus A300/A310", r"A3[01]0"), ("Airbus A320 family", r"A3(18|19|20|21)"), ("Airbus A330/A340", r"A3[34]0"), ("Airbus A350", r"A350"),
    ("Airbus A220", r"BD500"), ("Bombardier CRJ", r"CL6002[BCDE]"), ("Embraer 135/145", r"EMB1[34]5"),
    ("Embraer 170/190", r"ERJ1[79]"), ("Embraer 120", r"EMB120"), ("Dash 8", r"DHC8"), ("ATR 42/72", r"ATR"),
    ("MD-80/90 and DC-9", r"MD[89]|DC9"), ("MD-11 and DC-10", r"MD1[01]|DC10"), ("Saab 340", r"340[AB]|SF340"),
]
# Failure modes, from the first words of the file's part condition field.
MODES = [
    ("cracked", r"CRACK|FRACTUR|SPLIT"), ("corroded", r"CORRO|RUST|PITTED|EXFOL"), ("leaking", r"LEAK"),
    ("loose or missing", r"LOOSE|MISSING|DETACH|SEPARAT|DISCONN|DEPARTED|UNSECURE"), ("worn or chafed", r"WORN|CHAF|FRAY|GOUG|SCRATCH|SCOR"),
    ("broken or damaged", r"BROKE|DAMAG|DENT|BENT|TORN|DEFORM|BUCKL|PUNCT|SHEAR|SEVER|HOLE"), ("delaminated", r"DELAM|DISBOND|DEBOND"),
    ("burnt or overheated", r"BURN|OVERHEAT|OVERTEMP|SMOK|ARC|SHORT|FIRE|MELT|CHAR"), ("stuck or jammed", r"JAM|STUCK|BIND|SEIZ|STIFF|FROZEN"),
    ("false warning", r"FALSE|ERRONEOUS|SPURIOUS|UNCOMMAND|NUISANCE"),
    ("not working", r"INOP|FAIL|FAULT|MALF|DISCHARG|DEAD|DEPLET|EXPIRED|NON|UNABLE|LOW|DEFECT|INTERMIT|OUT|WEAK|ZERO|UNSERV"),
]
_MODES = [(name, re.compile(rf"\b({p})")) for name, p in MODES]
_PATTERNS = [(name, re.compile(p)) for name, p in FAMILIES]
_CACHE: dict[str, int] = {}


def family_of(model: str) -> int:
    """Index into FAMILIES, or -1 for aircraft that are not covered."""
    if model not in _CACHE:
        text = re.sub(r"[^A-Z0-9]", "", model.upper())
        _CACHE[model] = next((i for i, (_, p) in enumerate(_PATTERNS) if p.match(text)), -1)
    return _CACHE[model]


def part_name(raw: str) -> str:
    """One spelling per part: capitals, single spaces, no plural S."""
    text = re.sub(r"[^A-Z0-9 ]+", " ", raw.upper()).strip()
    text = re.sub(r"\s+", " ", text)
    return text[:-1] if len(text) > 4 and text.endswith("S") and not text.endswith(("SS", "US", "IS")) else text


def mode_of(condition: str) -> str:
    return next((name for name, p in _MODES if p.search(condition.upper())), "other")


def month_of(day: str) -> int:
    """Months since January of FIRST_YEAR from an ISO date."""
    return (int(day[:4]) - FIRST_YEAR) * 12 + int(day[5:7]) - 1


def month_name(month: int) -> str:
    return f"{FIRST_YEAR + month // 12}-{month % 12 + 1:02d}"


@dataclass
class Reports:
    month: np.ndarray
    family: np.ndarray
    cell: np.ndarray
    aircraft: np.ndarray
    operator: np.ndarray
    cells: list[tuple[int, str, str, str]]   # family index, system code, part name, failure mode
    skipped: dict[str, int]

    def __len__(self) -> int:
        return len(self.month)


def from_rows(rows) -> Reports:
    cells, aircraft, operators = {}, {}, {}
    out, seen = [], set()
    skipped = {"read": 0, "other aircraft": 0, "no part or code": 0, "no aircraft number": 0, "late or bad date": 0, "repeated": 0}
    for r in rows:
        skipped["read"] += 1
        family = family_of(r["AircraftModel"])
        if family < 0:
            skipped["other aircraft"] += 1
            continue
        part, code = part_name(r["PartName"]), r["JASCCode"].strip()
        if part in NO_PART or not re.fullmatch(r"\d{4}", code):
            skipped["no part or code"] += 1
            continue
        tail = r["RegistryNNumber"].strip().upper()
        if not tail:
            skipped["no aircraft number"] += 1
            continue
        try:
            found = r["DifficultyDate"]
            sent = month_of(r["SubmissionDate"])
            delay = sent - month_of(f"{found[6:10]}-{found[:2]}")
        except ValueError:
            delay = -1
        if not 0 <= delay <= MAX_DELAY or sent < 0:
            skipped["late or bad date"] += 1
            continue
        key = r["OperatorControlNumber"]
        if key and key in seen:
            skipped["repeated"] += 1
            continue
        seen.add(key)
        out.append((sent, family, cells.setdefault((family, code, part, mode_of(r["PartCondition"])), len(cells)),
                    aircraft.setdefault(tail, len(aircraft)),
                    operators.setdefault(r["OperatorDesignator"].strip(), len(operators))))
    table = np.array(out, dtype=np.int32).reshape(-1, 5)
    return Reports(*table.T, list(cells), skipped)


def read_folder(folder: Path):
    paths = sorted(folder.glob("SDR-*.csv"))
    if not paths:
        raise FileNotFoundError(f"no report files in {folder}; run scripts/fetch_reports.py first")
    for path in paths:
        with path.open(encoding="utf-8", errors="replace", newline="") as f:
            yield from csv.DictReader(f)


def load(folder: Path, cache: Path) -> Reports:
    """Read the files once, then reuse a compact copy."""
    names = [f"rules {RULES}"] + [f"{p.name}:{p.stat().st_size}" for p in sorted(folder.glob("SDR-*.csv"))]
    if cache.exists():
        saved = np.load(cache)
        if saved["names"].tolist() == names:
            cells = [(int(a), b, c, d) for a, b, c, d in saved["cells"].tolist()]
            return Reports(*saved["table"].T, cells, dict(zip(saved["why"].tolist(), saved["counts"].tolist())))
    r = from_rows(read_folder(folder))
    np.savez_compressed(cache, names=names, table=np.column_stack([r.month, r.family, r.cell, r.aircraft, r.operator]),
                        cells=np.array([(str(a), b, c, d) for a, b, c, d in r.cells]),
                        why=np.array(list(r.skipped)), counts=np.array(list(r.skipped.values())))
    return r
