"""Command line entry point."""
import argparse
import json
import re
import sys
from pathlib import Path


def line(x: dict) -> str:
    who = "one operator" if x["one_operator"] else f"{x['operators']} operators"
    return (f"{x['family']:<20} {x['code']}  {(x['part'] + ', ' + x['mode'])[:44]:<45}{x['aircraft_months']:>4} seen"
            f"{x['expected']:>7.1f} expected  {who}")


def do_scan(args) -> int:
    from .study import latest
    month, found = latest(Path(args.data), args.month)
    if args.family:
        found = [x for x in found if args.family.lower() in x["family"].lower()]
    shown = [x for x in found if args.all or not x["one_operator"]]
    if args.json:
        print(json.dumps(shown, indent=1))
        return 0
    print(f"Rising in the six months before {month}")
    for x in shown[:args.top]:
        print("  " + line(x))
    hidden = len(found) - len(shown)
    print(f"{len(shown)} rises shown by several operators" + (f"; {hidden} from one operator only (use --all)" if hidden else ""))
    return 0


def do_backtest(args) -> int:
    from .study import run, save
    result, examples = run(Path(args.data), args.start, args.end)
    print(f"{result['reports_used']:,} reports, alerts from {result['period'][0]} to {result['period'][1]}\n")
    print(f"{'':<20}{'alerts':>8}{'went on':>9}{'directive followed':>20}{'by chance':>11}")
    for k, v in result["went_on"].items():
        d = result["before_directive"][k]
        print(f"{k:<20}{v['alerts']:>8}{v['share']:>9.0%}{d['share']:>20.1%}{d['by_chance']:>11.1%}   lift {d['lift']:.2f}   went on by raw reports {v['share_by_raw_reports']:.0%}")
    if args.save:
        save(result, examples)
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="failwatch", description="Spots aircraft parts whose fault reports are rising.")
    commands = parser.add_subparsers(dest="command", required=True)
    scan = commands.add_parser("scan", help="list parts on the rise (needs the downloaded reports)")
    scan.add_argument("--month", help="look from the start of this month, as YYYY-MM; the default is the newest")
    scan.add_argument("--family", help="for example 'A320' or 'CRJ'")
    scan.add_argument("--all", action="store_true", help="include rises that come from one operator")
    scan.add_argument("--top", type=int, default=20)
    scan.add_argument("--json", action="store_true")
    test = commands.add_parser("backtest", help="measure alerts on past years (needs the downloaded reports)")
    test.add_argument("--start", default="2018-01")
    test.add_argument("--end", default="2027-01")
    test.add_argument("--save", action="store_true", help="write study/results.json and examples/cells.json")
    for sub in (scan, test):
        sub.add_argument("--data", default="data")
    commands.add_parser("demo", help="write demo/index.html, offline")
    args = parser.parse_args(argv)
    for value in (getattr(args, "month", None), getattr(args, "start", None), getattr(args, "end", None)):
        if value and not re.fullmatch(r"\d{4}-(0[1-9]|1[0-2])", value):
            parser.error(f"{value} is not a month like 2024-06")
    try:
        if args.command == "demo":
            from .demo import run_demo
            return run_demo()
        return {"scan": do_scan, "backtest": do_backtest}[args.command](args)
    except (ValueError, OSError) as error:
        print(f"failwatch: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
