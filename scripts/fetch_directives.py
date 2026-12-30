"""List FAA airworthiness directives from the Federal Register API, with the date each was proposed.

Two small searches per half year: final rules and proposed rules. They are joined by docket number.
"""
import json
import re
import time
import urllib.parse
import urllib.request
from pathlib import Path

API = "https://www.federalregister.gov/api/v1/documents.json"
OUT = Path(__file__).resolve().parent.parent / "data" / "directives"
FIELDS = ["title", "abstract", "document_number", "publication_date", "docket_ids", "html_url"]


def index(kind: str, start: str, end: str) -> list[dict]:
    query = [("per_page", 1000), ("conditions[agencies][]", "federal-aviation-administration"),
             ("conditions[type][]", kind), ("conditions[term]", '"Airworthiness Directives"'),
             ("conditions[publication_date][gte]", start), ("conditions[publication_date][lte]", end)]
    query += [("fields[]", f) for f in FIELDS]
    request = urllib.request.Request(f"{API}?{urllib.parse.urlencode(query)}",
                                     headers={"User-Agent": "Mozilla/5.0 (compatible; public-data-fetch)"})
    with urllib.request.urlopen(request, timeout=90) as reply:
        found = json.load(reply)
    if found["count"] > 1000:
        raise RuntimeError(f"{start}: more than one page")
    return [r for r in found.get("results", []) if re.match("Airworthiness Directives", r["title"] or "")]


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    for year in range(2011, 2027):
        for start, end in ((f"{year}-01-01", f"{year}-06-30"), (f"{year}-07-01", f"{year}-12-31")):
            for kind in ("RULE", "PRORULE"):
                path = OUT / f"{kind}-{start}.json"
                if not path.exists():
                    path.write_text(json.dumps(index(kind, start, end)))
                    print(kind, start, len(json.loads(path.read_text())), flush=True)
                    time.sleep(2)


if __name__ == "__main__":
    main()
