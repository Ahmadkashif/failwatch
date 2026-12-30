# failwatch

US airlines and repair shops send tens of thousands of aircraft fault reports to the FAA every year. When reports about a part jump, it is hard to tell a real problem from one aircraft in a long inspection, or one airline that started looking harder.

failwatch flags parts that turn up on more aircraft than expected, at more than one operator.

![Demo page: three jumps in reports, with checks that show which one is real](demo/screenshot.png)

## Quick start

```sh
uv run failwatch demo          # offline, writes demo/index.html
```

To scan the real reports, download them once (about 460 MB):

```sh
uv run python scripts/fetch_reports.py
uv run failwatch scan                              # the newest month
uv run failwatch scan --month 2024-06 --family CRJ
uv run failwatch scan --all                        # also show rises from one operator
```

## How it works

1. **Group.** Each report goes into a group: aircraft family, system code, part name and failure mode, such as "Boeing 757, 5311, frame, cracked".
2. **Count aircraft, not reports.** One heavy check can send in 200 reports for one aircraft. We count each aircraft once a month.
3. **Allow for activity.** The count in the last six months is compared with the group's share of its family over the three years before. If the whole family reports more, the bar moves too.
4. **Take out the biggest operator.** If the rise goes away without it, the alert is marked `one operator` and set aside.
5. **Alert** on at least 5 aircraft, twice the expected number, and odds under 1 in 10,000 by a negative binomial test.

These are fixed statistics. No language model is used.

## Measured results

We replayed January 2018 to June 2026 month by month. Each scan saw only reports already sent in. The settings were chosen on 2014 to 2017.

**Did the rise go on for six more months?**

| Alerts | Number | Went on, counted in aircraft | Went on, counted in raw reports |
|---|---|---|---|
| **failwatch** | 474 | 70% | 70% |
| Rises from one operator (set aside) | 887 | 61% | 64% |
| Raw report counts, strongest 474 | 474 | 41% | 57% |

"Went on" means at least 1.5 times the old level. We show both ways of counting because the first one suits failwatch.

**Did an FAA airworthiness directive follow? No more than by chance.** A directive that names the same aircraft, part and kind of fault followed 2.8% of 392 alerts within two years. For equally busy groups picked at random it was 3.0%. Raw counts did no better in a way we can tell from luck (3.6% against 2.7%, p = 0.16). An alert is a reason to look. It does not foresee FAA action.

To run it again (about a minute after the downloads):

```sh
uv run python scripts/fetch_directives.py
uv run failwatch backtest
```

## Limits

- **A lasting rise is not a confirmed defect.** It can also be a new inspection rule that several airlines follow, or a change in how a part is named.
- **No flight hours.** Activity is the number of aircraft that sent any report, which is a stand-in for fleet use.
- **"One operator" is not "harmless".** 61% of those rises went on too. They may be real problems on one fleet.
- **Directive matching is by words**: aircraft family, part name and fault in the sentence that gives the reason. It will miss directives that use another name, and some matches are loose.
- **Part names are typed by hand.** Plurals and punctuation are cleaned up. "FLOORBEAM" and "FLOOR BEAM" are still two parts.
- 24 airliner and regional families are covered. Light aircraft, helicopters and business jets are not.
- Three cleaning mistakes (blank part names, "discharged" read as "charred", and some 737 MAX counted as older 737s) were fixed after the first run on the test years. The alert settings did not change.

This is not maintenance, airworthiness or safety advice.

## Data

FAA Service Difficulty Reports and the Federal Register. No report file is in this repo. See [DATA_LICENSES.md](DATA_LICENSES.md).

## Licence

MIT, for the code.
