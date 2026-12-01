"""命令行入口：``python -m gbtk <triage|pick|blackrun> ...``"""
from __future__ import annotations

import argparse
import json
import sys

from . import __version__


def _cmd_triage(args: argparse.Namespace) -> int:
    from .record import Record, load
    from .triage import Measurement, triage

    record = load(args.record)
    problems = record.validate()
    m = Measurement(
        stage=args.stage,
        segments=args.segments,
        seconds_per_segment=args.seconds_per_segment,
        rss_per_segment_mb=args.rss_per_segment_mb,
        diagnostic_lines=args.diagnostic_lines,
        stderr_tail=args.stderr or "",
        wall_budget_s=args.wall_budget,
        rss_budget_mb=args.rss_budget,
    )
    verdict = triage(record, m)
    verdict["record_problems"] = problems
    if args.json:
        print(json.dumps(verdict, ensure_ascii=False, indent=2))
        return 0
    print(f"记录完整性：{'PASS' if not problems else 'FAIL'}")
    for p in problems:
        print(f"  - {p}")
    print(f"\n判定：{verdict['action']}")
    print(f"理由：{verdict['reason']}")
    print("依据：")
    for e in verdict["evidence"]:
        print(f"  - {e}")
    print(f"下一步：{verdict['next']}")
    return 0


def _cmd_pick(args: argparse.Namespace) -> int:
    from .pick import classify, summarize

    with open(args.catalogue, encoding="utf-8") as handle:
        catalogue = json.load(handle)
    with open(args.tasks, encoding="utf-8") as handle:
        tasks = json.load(handle)

    gaps = catalogue.get("gaps", [])
    assignments = (catalogue.get("desk") or {}).get("assignments") or {}
    decisions = classify(tasks, gaps, assignments)
    counts = summarize(decisions)

    if args.json:
        payload = {
            "summary": counts,
            "rows": [d.as_row() for d in decisions if args.cls in ("ALL", d.cls)],
        }
        print(json.dumps(payload, ensure_ascii=False, indent=2))
        return 0

    print("分类：" + "  ".join(f"{k}={v}" for k, v in counts.items()))
    print()
    rows = [d for d in decisions if d.cls == args.cls or args.cls == "ALL"]
    rows.sort(key=lambda d: (-d.age_hours if args.oldest else d.age_hours))
    shown = rows[: args.limit]
    print(f"{'task_id':56s} {'class':18s} {'points':>6s} {'age_h':>7s}  track")
    for d in shown:
        print(f"{d.task_id:56s} {d.cls:18s} {d.points:6d} {d.age_hours:7.2f}  {d.track}")
    if len(rows) > len(shown):
        print(f"... 另有 {len(rows) - len(shown)} 条，用 --limit 调整")
    return 0


def _cmd_blackrun(args: argparse.Namespace) -> int:
    from .blackrun import geometric_samples, scan

    ys = [int(x) for x in args.y.split(",") if x.strip()]
    samples = geometric_samples(args.start, args.stop, args.count)
    rows: list[dict] = []
    for y in ys:
        rows.extend(scan(y, [n for n in samples if n > 2 * y]))
    if not rows:
        print("没有满足 n > 2y 的样本：把 --start 调大或 --y 调小", file=sys.stderr)
        return 2

    header = ["y", "n", "primes", "black_run", "white", "density", "j_over_sqrt_n", "j_random_ref"]
    if args.out:
        with open(args.out, "w", encoding="utf-8") as handle:
            handle.write(",".join(header) + "\n")
            for r in rows:
                handle.write(",".join(str(r[k]) for k in header) + "\n")
        print(f"写入 {args.out}（{len(rows)} 行）")
    print(("%8s %12s %8s %9s %9s %8s" % ("y", "n", "black_run", "white", "J/sqrtN", "rand_ref")))
    for i, r in enumerate(rows):
        if args.every <= 1 or i % args.every == 0:
            print("%8d %12d %8d %9d %8.3f %8.0f" % (
                r["y"], r["n"], r["black_run"], r["white"], r["j_over_sqrt_n"], r["j_random_ref"]))
    return 0


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(prog="gbtk", description="goldbach-toolsmith")
    ap.add_argument("--version", action="version", version=f"gbtk {__version__}")
    sub = ap.add_subparsers(dest="cmd", required=True)

    t = sub.add_parser("triage", help="把一条失败回执判成一个下一步")
    t.add_argument("--record", required=True, help="六行文本或 JSON")
    t.add_argument("--stage", default="unknown", help="stage1 / stage2 / local / judge")
    t.add_argument("--segments", type=int, default=None)
    t.add_argument("--seconds-per-segment", type=float, default=None)
    t.add_argument("--rss-per-segment-mb", type=float, default=None)
    t.add_argument("--diagnostic-lines", type=int, default=None)
    t.add_argument("--stderr", default="", help="stderr 末尾若干行（用于识别爆栈）")
    t.add_argument("--wall-budget", type=float, default=1800.0)
    t.add_argument("--rss-budget", type=float, default=16 * 1024.0)
    t.add_argument("--json", action="store_true")
    t.set_defaults(func=_cmd_triage)

    p = sub.add_parser("pick", help="把任务分成能碰 / 别碰")
    p.add_argument("--catalogue", required=True, help="catalogue-status 的 JSON")
    p.add_argument("--tasks", required=True, help="任务列表 JSON（含 id/points/track）")
    p.add_argument("--class", dest="cls", default="OPEN", choices=["ALL", "OPEN", "LEASED", "PROVED", "PROVED_UNPUBLISHED", "CUT_REMNANT"])
    p.add_argument("--limit", type=int, default=20)
    p.add_argument("--oldest", action="store_true", help="按上架时长降序（默认升序=最新）")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=_cmd_pick)

    b = sub.add_parser("blackrun", help="测最长内部黑段 J_y(N)")
    b.add_argument("--y", required=True, help="筛限，可逗号分隔多个：1000,10000")
    b.add_argument("--start", type=int, default=200_000)
    b.add_argument("--stop", type=int, default=2_000_000)
    b.add_argument("--count", type=int, default=20)
    b.add_argument("--every", type=int, default=1, help="只打印每 k 行")
    b.add_argument("--out", default=None, help="输出 CSV 路径")
    b.set_defaults(func=_cmd_blackrun)
    return ap


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
