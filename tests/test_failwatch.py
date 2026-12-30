import json
from pathlib import Path

import numpy as np
import pytest

from failwatch import cli
from failwatch.backtest import follow_table, goes_on, score
from failwatch.demo import readings, verdict
from failwatch.detect import STRENGTH, Counts, find_rises, log_tail
from failwatch.directives import link, load_directives, phrases
from failwatch.reports import FAMILIES, family_of, from_rows, mode_of, month_of, part_name

ROOT = Path(__file__).resolve().parents[1]
NAMES = [n for n, _ in FAMILIES]
ALERT = 48  # first month after the recent window in the made-up histories


def row(month, tail, operator="AAAA", part="FRAME", condition="CRACKED", code="5311", model="757222", n=[0]):
    n[0] += 1
    day = f"{2010 + month // 12}-{month % 12 + 1:02d}"
    return {"AircraftModel": model, "PartName": part, "PartCondition": condition, "JASCCode": code, "RegistryNNumber": tail,
            "OperatorDesignator": operator, "OperatorControlNumber": str(n[0]),
            "DifficultyDate": f"{day[5:]}/10/{day[:4]}", "SubmissionDate": f"{day}-15T00:00:00"}


def fleet(months=54, per_operator=20, operators=("AAAA", "BBBB", "CCCC")):
    """Synthetic background: every month each operator reports a light on 20 aircraft."""
    return [row(m, f"{o}{i}", o, "LIGHT", "INOPERATIVE", "3350") for m in range(months) for o in operators for i in range(per_operator)]


def rises(rows, start=ALERT, stop=ALERT + 1):
    r = from_rows(rows)
    return [(r.cells[x.cell][2], x) for x in find_rises(r, start, stop, STRENGTH)]


# 1. Grouping
def test_spelling_variants_share_a_group():
    assert part_name("  seat-track ") == part_name("SEAT  TRACKS") == "SEAT TRACK"
    assert part_name("COMPASS") == "COMPASS"
    r = from_rows([row(1, "N1", part="SEAT TRACK"), row(1, "N2", part="Seat Tracks", condition="CRACKS FOUND")])
    assert len(r.cells) == 1


@pytest.mark.parametrize("text,mode", [("DISCHARGED", "not working"), ("CHARRED", "burnt or overheated"), ("CRACKED", "cracked"),
                                       ("FALSE ACTIVATION", "false warning"), ("", "other")])
def test_failure_modes(text, mode):
    assert mode_of(text) == mode


@pytest.mark.parametrize("model,family", [("7377H4", "Boeing 737 NG"), ("7373H4", "Boeing 737 Classic"), ("737990ER", "Boeing 737 NG"),
                                          ("CL6002B19", "Bombardier CRJ"), ("A321231", "Airbus A320 family"), ("MD1010F", "MD-11 and DC-10"),
                                          ("7378", "Boeing 737 MAX"), ("7378200", "Boeing 737 MAX"), ("73782R", "Boeing 737 NG"), ("MD88", "MD-80/90 and DC-9"), ("172S", None)])
def test_families(model, family):
    assert (NAMES[family_of(model)] if family_of(model) >= 0 else None) == family


# 2. Aircraft, not reports
def test_a_rise_on_many_aircraft_is_found():
    extra = [row(m, f"{o}{i + m % 6}", o) for m in range(42, 48) for o in ("AAAA", "BBBB", "CCCC") for i in range(3)]
    found = rises(fleet() + extra)
    assert [p for p, _ in found] == ["FRAME"] and not found[0][1].one_operator


def test_hundreds_of_reports_on_one_aircraft_raise_nothing():
    assert rises(fleet() + [row(m, "AAAA1") for m in range(42, 48) for _ in range(100)]) == []


def test_four_aircraft_reported_every_month_are_still_too_few():
    assert rises(fleet() + [row(m, f"AAAA{i}") for m in range(42, 48) for i in range(4)]) == []


# 3. One operator
def test_one_operators_campaign_is_set_aside():
    extra = [row(m, f"AAAA{i}") for m in range(42, 48) for i in range(8)]
    (part, x), = rises(fleet() + extra)
    assert part == "FRAME" and x.one_operator and x.operators == 1


def test_a_token_second_operator_does_not_hide_a_campaign():
    extra = [row(m, f"AAAA{i}") for m in range(42, 48) for i in range(8)] + [row(45, "BBBB1", "BBBB")]
    assert rises(fleet() + extra)[0][1].one_operator


# 4. Whole family
def test_a_busier_family_does_not_set_off_its_parts():
    steady = [row(m, f"AAAA{i}") for m in range(54) for i in range(2)]
    more = [row(m, f"DDDD{i}", "DDDD", part, "CRACKED") for m in range(42, 48) for i in range(60) for part in (["FRAME"] if i < 2 else ["LIGHT"])]
    assert not any(p == "FRAME" for p, _ in rises(fleet() + steady + more))


# 5. No peeking
def test_later_reports_do_not_change_a_scan():
    extra = [row(m, f"{o}{i}", o) for m in range(42, 48) for o in ("AAAA", "BBBB") for i in range(5)]
    future = [row(m, f"CCCC{i}", "CCCC") for m in range(48, 54) for i in range(20)]
    pick = lambda found: [(p, x.aircraft_visits, x.expected, x.strength) for p, x in found]
    assert pick(rises(fleet() + extra)) == pick(rises(fleet() + extra + future))


def test_late_batches_and_repeats_are_dropped():
    late = {**row(40, "AAAA1"), "DifficultyDate": "01/10/2011"}
    once = row(40, "AAAA1")
    r = from_rows([late, once, dict(once), {**row(3, "N1"), "SubmissionDate": "bad"}])
    assert len(r) == 1 and r.skipped["late or bad date"] == 2 and r.skipped["repeated"] == 1


def test_a_lasting_rise_alerts_once():
    extra = [row(m, f"{o}{i}", o) for m in range(42, 54) for o in ("AAAA", "BBBB") for i in range(5)]
    assert len([p for p, x in rises(fleet() + extra, 44, 54) if p == "FRAME"]) == 1


def test_tail_chance_matches_a_direct_sum():
    """Against a plain sum of negative binomial terms, including a value too small for 1 - cdf."""
    from math import comb
    base, odds = 7, 0.25  # base + 0.5 is not whole, so bracket it with whole numbers
    p = odds / (1 + odds)
    direct = lambda r, x: sum(comb(k + r - 1, k) * p**k * (1 - p)**r for k in range(x, 400))
    for x in (1, 6, 40):
        got = 10 ** log_tail(np.array([x]), np.array([base]), np.array([odds]))[0]
        assert direct(7, x) < got < direct(8, x)


# 6 and 7. The backtest
def test_goes_on_looks_only_at_the_months_after():
    grow = [row(m, f"{o}{i}", o) for m in range(42, 48) for o in ("AAAA", "BBBB") for i in range(5)]
    stay = [row(m, f"{o}{i}", o) for m in range(48, 54) for o in ("AAAA", "BBBB") for i in range(5)]
    for rows, answer in ((grow, False), (grow + stay, True)):
        r = from_rows(fleet() + rows)
        cell = next(i for i, c in enumerate(r.cells) if c[2] == "FRAME")
        assert goes_on(cell, 48, Counts.build(r)) is answer


def test_directive_must_match_aircraft_part_and_fault(tmp_path):
    rule = {"title": "Airworthiness Directives; The Boeing Company Airplanes", "document_number": "2020-1", "publication_date": "2020-05-01",
            "abstract": "The FAA is adopting a new AD for all Model 757-200 airplanes. This AD was prompted by reports of cracking in a certain floor beam. This AD requires inspecting the seat track.",
            "docket_ids": ["Docket No. FAA-2019-0001"], "html_url": "x"}
    (tmp_path / "RULE-a.json").write_text(json.dumps([rule]))
    (tmp_path / "PRORULE-a.json").write_text(json.dumps([{**rule, "publication_date": "2019-09-01"}]))
    found = load_directives(tmp_path)
    assert found[0]["first"] == "2019-09-01"
    b757, a320 = NAMES.index("Boeing 757"), NAMES.index("Airbus A320 family")
    cells = [(b757, "5315", "FLOOR BEAM", "cracked"), (b757, "5315", "FLOOR BEAM", "corroded"), (a320, "5315", "FLOOR BEAM", "cracked"),
             (b757, "5347", "SEAT TRACK", "cracked")]
    assert link(found, cells, NAMES) == {0: [0]}


def test_a_directive_before_the_alert_does_not_count():
    table = follow_table({0: [0]}, [60], 1, 100)[0]
    assert table[60] and table[37] and not table[61] and not table[36]


def test_score_finds_no_lift_where_there_is_none():
    r = from_rows(fleet(months=54) + [row(m, f"AAAA{i}", part=f"PART {k}") for k in range(40) for m in range(54) for i in range(2)])
    counts = Counts.build(r)
    table = np.random.default_rng(0).random((len(r.cells), 60)) < 0.3
    alerts = [(c, m) for c in range(1, len(r.cells)) for m in range(20, 50, 3)]
    assert 0.8 < score(alerts, table, counts)["lift"] < 1.2


# Demo and command line
def test_demo_verdicts_follow_from_the_shipped_counts():
    examples = json.loads((ROOT / "examples" / "cells.json").read_text())
    assert len(examples) == 3
    for e in examples:
        assert verdict(e, readings(e)) == e["kind"]


def test_demo_page_is_self_contained(monkeypatch, tmp_path, capsys):
    for name in ("examples", "study"):
        (tmp_path / name).symlink_to(ROOT / name)
    monkeypatch.chdir(tmp_path)
    assert cli.main(["demo"]) == 0
    page = (tmp_path / "demo" / "index.html").read_text()
    assert "__DATA__" not in page and "src=" not in page and "stylesheet" not in page


def test_scan_without_data_explains_itself(tmp_path, capsys):
    assert cli.main(["scan", "--data", str(tmp_path)]) == 2
    assert "fetch_reports.py" in capsys.readouterr().err
    with pytest.raises(SystemExit):
        cli.main(["scan", "--month", "2024-13"])


def test_months():
    assert month_of("2010-01-05") == 0 and month_of("2026-12-31") == 203
    assert "FLOOR BEAM" in phrases("cracks in the floor beams.")
