"""Download the FAA's yearly Service Difficulty Report files, one at a time. Finished files are kept."""
import shutil
import sys
import time
import urllib.request
from pathlib import Path

PAGE = "https://www.faa.gov/av-info/download_SDR"
FILE = "https://external.apic4e.faa.gov/sdrs/retrieve/SDR-{year}.csv"
OUT = Path(__file__).resolve().parent.parent / "data" / "sdr"


def main() -> None:
    first, last = (int(a) for a in sys.argv[1:3]) if len(sys.argv) > 2 else (2010, 2026)
    OUT.mkdir(parents=True, exist_ok=True)
    for year in range(first, last + 1):
        path = OUT / f"SDR-{year}.csv"
        if path.exists():
            continue
        request = urllib.request.Request(FILE.format(year=year), headers={"User-Agent": "Mozilla/5.0 (compatible; public-data-fetch)"})
        part = path.with_suffix(".part")
        with urllib.request.urlopen(request, timeout=120) as reply, part.open("wb") as out:
            shutil.copyfileobj(reply, out)
        part.rename(path)
        print(year, f"{path.stat().st_size / 1e6:.1f} MB", flush=True)
        time.sleep(3)


if __name__ == "__main__":
    main()
