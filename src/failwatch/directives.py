"""Airworthiness directives as an independent check: did a rise come before the FAA acted?"""
import json
import re
from pathlib import Path

from .reports import month_of, part_name

# How each family is written in the text of a directive.
NAMES = {
    "Boeing 717": r"\b717-200", "Boeing 727": r"\b727\b",
    "Boeing 737 Classic": r"\b737-[345]00|737-100, -200, -200C, -300|all (The )?Boeing Company Model 737 airplanes",
    "Boeing 737 NG": r"\b737-[6789]00|\b737-900ER|-[6789]00(ER)?,? (series|and|airplanes)", "Boeing 737 MAX": r"\b737-(8|9|8200)\b(?!00)",
    "Boeing 747": r"\b747", "Boeing 757": r"\b757", "Boeing 767": r"\b767", "Boeing 777": r"\b777", "Boeing 787": r"\b787",
    "Airbus A300/A310": r"\bA3[01]0", "Airbus A320 family": r"\bA3(18|19|20|21)\b", "Airbus A330/A340": r"\bA3[34]0",
    "Airbus A350": r"\bA350", "Airbus A220": r"\bBD-500", "Bombardier CRJ": r"\bCL-600-2[BCDE]", "Embraer 135/145": r"\bEMB-1[34]5",
    "Embraer 170/190": r"\bERJ 1[79]0", "Embraer 120": r"\bEMB-120", "Dash 8": r"\bDHC-8", "ATR 42/72": r"\bATR ?[47]2",
    "MD-80/90 and DC-9": r"\bMD-[89]\d|\bDC-9", "MD-11 and DC-10": r"\bMD-1[01]|\bDC-10", "Saab 340": r"\b340[AB]\b|SF340",
}
_NAMES = {k: re.compile(v) for k, v in NAMES.items()}
# Part names too general to tie a report to a directive.
VAGUE = {"ENGINE", "AIRCRAFT", "SYSTEM", "UNKNOWN", "STRUCTURE", "PART", "WING", "FUSELAGE", "COMPUTER", "CONTROL", "UNIT",
         "AIRPLANE", "ASSEMBLY", "ASSY", "NONE", "INDICATOR", "INDICATION", "MODULE", "EQUIPMENT", "DISPLAY", "SOFTWARE", "LEFT", "RIGHT"}


def load_directives(folder: Path) -> list[dict]:
    """Final rules prompted by reports, each dated from its first proposal if there was one."""
    proposals: dict[str, str] = {}
    for path in sorted(folder.glob("PRORULE-*.json")):
        for r in json.loads(path.read_text()):
            for docket in dockets(r):
                proposals[docket] = min(proposals.get(docket, "9999"), r["publication_date"])
    out = []
    for path in sorted(folder.glob("RULE-*.json")):
        for r in json.loads(path.read_text()):
            text = re.sub(r"\s+", " ", r["abstract"] or "")
            if not re.search(r"prompted by .{0,80}\breports?\b", text, re.I) or re.search(r"correct|withdraw", r["title"], re.I):
                continue
            families = [k for k, p in _NAMES.items() if p.search(text)]
            if not families:
                continue
            first = min([proposals[d] for d in dockets(r) if d in proposals] + [r["publication_date"]])
            out.append({"document": r["document_number"], "published": r["publication_date"], "first": first,
                        "month": month_of(first), "families": families, "reason": reason(text), "url": r["html_url"]})
    return sorted(out, key=lambda d: d["first"])


def dockets(rule: dict) -> list[str]:
    return [m.group() for d in rule.get("docket_ids") or [] if (m := re.search(r"FAA-\d{4}-\d+", d))]


def reason(text: str) -> str:
    found = re.search(r"[^.]*prompted by [^.]*(?:\.\d[^.]*)*\.", text)
    return found.group().strip() if found else ""


def phrases(text: str) -> set[str]:
    """Every run of one to five words, spelled the way part names are."""
    words = re.sub(r"[^A-Z0-9 ]+", " ", text.upper()).split()
    runs = {" ".join(words[i:i + n]) for n in range(1, 6) for i in range(len(words) - n + 1)}
    return {part_name(r) for r in runs}


# Words a directive uses for each failure mode.
SAYS = {"cracked": r"crack|fractur|fatigue", "corroded": r"corro", "leaking": r"leak", "loose or missing": r"loose|missing|detach|separat|disconnect|migrat",
        "worn or chafed": r"\bw[eo][a]?r[n]?\b|wearing|chaf|fray", "broken or damaged": r"broken|damag|ruptur|fail|deform|bent|fractur", "delaminated": r"delamin|disbond|debond",
        "burnt or overheated": r"burn|overheat|smok|fire|arcing|short", "stuck or jammed": r"jam|stuck|bind|seiz|restrict", "false warning": r"false|erroneous|uncommanded|spurious|misleading",
        "not working": r"fail|fault|malfunction|inoperative|loss of|did not|low pressure"}
_SAYS = {k: re.compile(v, re.I) for k, v in SAYS.items()}


def link(directives: list[dict], cells: list[tuple[int, str, str, str]], families: list[str]) -> dict[int, list[int]]:
    """For each cell, the directives naming its aircraft family, its part and its failure mode."""
    naming: dict[str, list[int]] = {}
    for i, d in enumerate(directives):
        for phrase in phrases(d["reason"]):
            naming.setdefault(phrase, []).append(i)
    out: dict[int, list[int]] = {}
    for cell, (family, _, part, mode) in enumerate(cells):
        if part in VAGUE or len(part) < 4 or mode not in _SAYS:
            continue
        mine = [i for i in naming.get(part, []) if families[family] in directives[i]["families"]
                and _SAYS[mode].search(directives[i]["reason"])]
        if mine:
            out[cell] = mine
    return out
