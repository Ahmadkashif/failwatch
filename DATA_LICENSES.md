# Data sources and terms

## FAA Service Difficulty Reports

- **Source:** "Download Service Difficulty Reports (SDR) by Year", https://www.faa.gov/av-info/download_SDR. The page links one CSV file per year.
- **Fetched:** 2026-12-30, years 2010 to 2026, one file at a time with `scripts/fetch_reports.py`.
- **Terms:** the download page states no licence. US law says: "Copyright protection under this title is not available for any work of the United States Government" (17 U.S.C. 105, read at https://www.copyright.gov/title17/92chap1.html on 2026-12-31). The reports themselves are written by airlines and repair shops and published by the FAA.
- **In the repo:** no report, no free text, no registration number and no operator name. `examples/cells.json` holds monthly totals for three parts, and `study/results.json` holds summary results.

## Federal Register airworthiness directives

- **Source:** Federal Register API, https://www.federalregister.gov/api/v1/documents.json. Titles, abstracts, dates and docket numbers for final and proposed rules, 2011 to 2026.
- **Fetched:** 2026-12-30, two small searches per half year with a pause, using `scripts/fetch_directives.py`. The site asks programs to use its API, which this does.
- **Terms:** "Any person may reproduce or republish, without restriction, any material appearing in any regular or special edition of the Federal Register." (1 CFR 2.6, read at https://www.law.cornell.edu/cfr/text/1/2.6 on 2026-12-31.)
- **In the repo:** `study/results.json` quotes one sentence from each directive that followed an alert.

The MIT licence covers our code only.
