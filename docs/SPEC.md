# failwatch: spec

**User.** A reliability engineer or repair shop planner who wants to know which aircraft parts have started failing more often, without reading thousands of fault reports.

**Core idea.** A jump in fault reports has three common causes: a real rise, one aircraft in a long inspection, or one operator that started looking. The tool counts aircraft instead of reports, compares with how many aircraft of the same family are reporting, and then takes out the operator that adds most. What is left is worth attention.

## Acceptance criteria

1. Reports are grouped by aircraft family, system code, part name and failure mode. Spelling variants of a part name and condition fall in the same group.
2. An alert needs at least 5 different aircraft and twice the expected number, with a tail chance below 1 in 10,000. Many reports on one aircraft never raise one.
3. A rise that disappears without its biggest operator is labelled `one operator` and kept out of the main list.
4. If a whole family sends in more reports, its parts do not all raise alerts.
5. A scan for a month uses only reports submitted before that month.
6. On later years, the share of alerts that go on is compared with raw report counts, at the same number of alerts.
7. Alerts are compared with later FAA airworthiness directives, against chance, and the result is reported whichever way it falls.

## Out of scope

- Causes, risk levels and maintenance advice.
- Failure rates per flight hour. The reports do not hold flight hours for the whole fleet.
- Light aircraft, helicopters and business jets, which send in too few reports.
