# Status: done

- **Tests:** `uv run pytest` gives `35 passed`, run from a clean copy without the downloaded reports.
- **Demo:** `uv run failwatch demo`, offline, under a second after install.
- **Checked:** 2026-12-31.

| # | Acceptance criterion | Evidence |
|---|---|---|
| 1 | Groups ignore spelling variants | `test_spelling_variants_share_a_group`, `test_failure_modes`, `test_families` |
| 2 | Aircraft are counted, not reports | `test_hundreds_of_reports_on_one_aircraft_raise_nothing`, `test_four_aircraft_reported_every_month_are_still_too_few` |
| 3 | One operator's rise is set aside | `test_one_operators_campaign_is_set_aside`, also with a token second operator |
| 4 | A busier family sets nothing off | `test_a_busier_family_does_not_set_off_its_parts` |
| 5 | No later reports are used | `test_later_reports_do_not_change_a_scan` |
| 6 | Compared with raw counts on later years | `study/results.json`: 70% of 474 alerts went on, against 41% for raw counts |
| 7 | Compared with directives and chance | `study/results.json`: 2.8% of 392 alerts, 3.0% by chance. No early warning of directives |

The tests use made-up reports. All measured results come from the real FAA files.

## Known gaps

- Alerts do not foresee airworthiness directives any better than chance.
- No flight hours, so activity is measured by aircraft that sent any report.
- 61% of the rises set aside as `one operator` also went on. Some will be real problems on one fleet.
- "FLOORBEAM" and "FLOOR BEAM" are counted as different parts.
- Three data cleaning fixes were made after the first run on the test years. The alert settings were not changed.
