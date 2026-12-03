"""Command line: `uv run bsemc <command>`. Every command is safe to re-run."""

import argparse
import json
from datetime import UTC, datetime

from .core.config import get_settings
from .core.db import session_scope
from .core.logging import configure_logging


def _dt(s: str) -> datetime:
    d = datetime.fromisoformat(s)
    return d if d.tzinfo else d.replace(tzinfo=UTC)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="bsemc")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("sync-registry", help="load data/registry and data/private into Postgres")
    p = sub.add_parser("ingest", help="fetch sources, store documents, resolve entities")
    p.add_argument("--source", action="append", help="source slug (repeatable); default all enabled")
    p.add_argument("--since", type=_dt)
    p.add_argument("--until", type=_dt, help="backfill window end (marks documents low fidelity)")
    sub.add_parser("cluster", help="detect events and cluster resolved documents")
    p = sub.add_parser("digest", help="assemble a digest for a window (default: last 24h)")
    p.add_argument("--watchlist", default="flagship-one")
    p.add_argument("--start", type=_dt)
    p.add_argument("--end", type=_dt)
    p.add_argument("--hours", type=int, default=24)
    p.add_argument("--cadence", default="daily")
    p.add_argument("--preview", action="store_true", help="do not mark as assembled for sending")
    p.add_argument("--no-llm", action="store_true")
    p.add_argument("--no-prices", action="store_true")
    p.add_argument("--out", help="also write the HTML to this file")
    p = sub.add_parser("approve", help="a human approves a digest for sending")
    p.add_argument("digest_id", type=int)
    p.add_argument("--by", required=True)
    p = sub.add_parser("send", help="send an approved digest (SMTP, or the outbox folder)")
    p.add_argument("digest_id", type=int)
    p = sub.add_parser(
        "backfill", help="replay a past window: ingest it (low fidelity), then build its digest"
    )
    p.add_argument("--start", type=_dt, required=True)
    p.add_argument("--end", type=_dt, required=True)
    p.add_argument("--watchlist", default="flagship-one")
    p.add_argument("--period", help="period key, default the end date")
    p.add_argument("--skip-ingest", action="store_true")
    p.add_argument("--no-llm", action="store_true")
    p = sub.add_parser("eval", help="score digests against the gold set and labels")
    p.add_argument("dataset")
    p.add_argument("digest_ids", type=int, nargs="+")
    p.add_argument("--baseline", action="store_true", help="also list the naive B0 ranking for labelling")
    p = sub.add_parser("rerender", help="re-render stored briefings with the current email template")
    p.add_argument("digest_ids", type=int, nargs="*")
    p.add_argument("--out", help="write one briefing's HTML to this file (preview only)")
    p.add_argument("--save", action="store_true", help="store the new HTML on unsent briefings")
    p.add_argument("--all", action="store_true", help="every unsent briefing whose items still exist")
    p = sub.add_parser("admin-user", help="set the admin sign-in (asks for the password, writes .env)")
    p.add_argument("username")
    p.add_argument("--env-file", default=".env", help="the .env file the API reads (default: ./.env)")
    p.add_argument("--password-stdin", action="store_true", help="read the password from stdin")
    p = sub.add_parser("import-tickers", help="load the club's tickers.csv (ticker,exchange,name,role)")
    p.add_argument("path")
    p.add_argument("--watchlist", default="flagship-one")
    p.add_argument("--replace", action="store_true", help="also remove securities the file leaves out")
    p = sub.add_parser("export-tickers", help="write the watchlist as tickers.csv (no weights)")
    p.add_argument("--watchlist", default="flagship-one")
    p = sub.add_parser("monthly", help="build the monthly portfolio report (club scope 3.1)")
    p.add_argument("--month", help="YYYY-MM (default: last month)")
    p.add_argument("--watchlist", default="flagship-one")
    p.add_argument("--preview", action="store_true")
    p.add_argument("--no-llm", action="store_true")
    p.add_argument("--out", help="also write the HTML to this file")
    p = sub.add_parser("universe-refresh", help="rebuild the EM universe and its screener metrics")
    p.add_argument("--top", type=int, default=400, help="members (by index weight) to price")
    p.add_argument("--fundamentals", type=int, default=150, help="members to fetch valuations for")
    p.add_argument("--file", help="a local SPEM holdings .xlsx instead of downloading it")
    sub.add_parser("expire", help="mark briefings left unsent 36h after their window as expired")
    p = sub.add_parser("resolve", help="ticker resolution, e.g. `bsemc resolve HVN`")
    p.add_argument("code")
    p.add_argument("--mic")
    args = ap.parse_args(argv)
    configure_logging(get_settings())

    if args.cmd == "sync-registry":
        from .registry import sync_all

        with session_scope() as s:
            print(json.dumps(sync_all(s).counts, indent=1))
    elif args.cmd == "ingest":
        from .pipeline import ingest

        with session_scope() as s:
            rep = ingest(s, args.source, since=args.since, until=args.until)
            for r in rep.results:
                print(
                    f"{r.source:16} fetched {r.fetched:4} new {r.new:4} versions {r.versions:3} dup {r.duplicates:4} errors {len(r.errors)}"
                )
                for e in r.errors[:3]:
                    print("   ", e[:200])
            print(f"resolved {rep.resolved}")
    elif args.cmd == "cluster":
        from .events.cluster import Clusterer, close_stale, merge_similar

        with session_scope() as s:
            print(Clusterer(s).run(), "merged", merge_similar(s), "closed", close_stale(s))
    elif args.cmd == "digest":
        from datetime import timedelta

        from .core.clock import utcnow
        from .llm.client import default_llm
        from .pipeline import build_digest

        end = args.end or utcnow()
        start = args.start or end - timedelta(hours=args.hours)
        llm = None if args.no_llm else default_llm()
        with session_scope() as s:
            res = build_digest(
                s,
                args.watchlist,
                start,
                end,
                cadence=args.cadence,
                preview=args.preview,
                llm=llm,
                with_prices=not args.no_prices,
            )
            print(
                f"digest {res.digest.id} ({res.digest.status}, {res.digest.day_kind}): {res.digest.subject}"
            )
            print(json.dumps(res.stats, indent=1, default=str))
            if args.out:
                from pathlib import Path

                Path(args.out).write_text(res.digest.html, encoding="utf-8")
                print("wrote", args.out)
    elif args.cmd == "approve":
        from .delivery.models import Digest

        with session_scope() as s:
            d = s.get(Digest, args.digest_id)
            if d is None or d.status not in ("assembled", "approved"):
                print("only an assembled digest can be approved")
                return 1
            d.status, d.approved_by = "approved", args.by
            print(f"digest {d.id} approved by {args.by}")
    elif args.cmd == "send":
        from .delivery.send import send_digest

        with session_scope() as s:
            print(send_digest(s, args.digest_id))
    elif args.cmd == "backfill":
        from .llm.client import default_llm
        from .pipeline import build_digest, ingest

        with session_scope() as s:
            if not args.skip_ingest:
                rep = ingest(s, None, since=args.start, until=args.end)
                for r in rep.results:
                    print(
                        f"{r.source:16} fetched {r.fetched:4} new {r.new:4} dup {r.duplicates:4} errors {len(r.errors)}"
                    )
            res = build_digest(
                s,
                args.watchlist,
                args.start,
                args.end,
                period_key=args.period or f"replay-{args.end.date()}",
                preview=True,
                llm=None if args.no_llm else default_llm(),
                with_prices=False,
                window_label=f"Replay {args.start:%d %b %H:%M} to {args.end:%d %b %H:%M} UTC (backfill: low fidelity)",
            )
            print(f"digest {res.digest.id}: {res.digest.subject}")
            print(json.dumps({k: v for k, v in res.stats.items() if k != "cluster"}, default=str))
    elif args.cmd == "eval":
        from dataclasses import asdict

        from .delivery.models import Digest
        from .evaluation.service import EVAL_DIR, baseline_ranking, evaluate_digest, load_yaml, save_run

        gold = (load_yaml(EVAL_DIR / f"gold-{args.dataset}.yaml") or {}).get("events", [])
        labels = {
            (f"{x['period']}|{x['url']}" if x.get("period") else x["url"]): x
            for x in (load_yaml(EVAL_DIR / f"labels-{args.dataset}.yaml") or {}).get("labels", [])
        }
        with session_scope() as s:
            for did in args.digest_ids:
                d = s.get(Digest, did)
                if d is None:
                    continue
                result = evaluate_digest(s, d, gold, labels)
                print(json.dumps(asdict(result), indent=1, default=str))
                save_run(
                    s,
                    args.dataset,
                    d.window_start,
                    d.window_end,
                    "backfill" if "replay" in d.period_key else "live",
                    asdict(result),
                    d.profile_id,
                )
                if args.baseline:
                    terms = [
                        "Exxaro",
                        "Vietnam Airlines",
                        "TSMC",
                        "Taiwan Semiconductor",
                        "Samsung Electronics",
                        "Dr Reddy",
                        "Dr. Reddy",
                        "BHP",
                        "iShares MSCI Peru",
                    ]
                    for b in baseline_ranking(s, d.window_start, d.window_end, terms):
                        print("B0 |", b["title"][:110])
    elif args.cmd == "rerender":
        from pathlib import Path

        from sqlalchemy import func, select

        from .delivery.models import Digest, DigestItem
        from .delivery.naming import briefing_subject
        from .delivery.render import rerender

        with session_scope() as s:
            ids = args.digest_ids or (
                list(s.scalars(select(Digest.id).order_by(Digest.id))) if args.all else []
            )
            for did in ids:
                d = s.get(Digest, did)
                if d is None:
                    print(f"{did}: no such briefing")
                    continue
                n = (
                    s.scalar(select(func.count()).select_from(DigestItem).where(DigestItem.digest_id == did))
                    or 0
                )
                if n == 0 and int((d.stats or {}).get("selected", 0)) > 0:
                    print(
                        f"{did}: items no longer stored (events were re-clustered); keeping its existing HTML"
                    )
                    continue
                html = rerender(s, d)
                if args.out:
                    Path(args.out).write_text(html, encoding="utf-8")
                    print(f"{did}: wrote {args.out}")
                if args.save:
                    if d.status == "sent":
                        print(f"{did}: sent briefings are never rewritten")
                        continue
                    d.html = html
                    d.subject = briefing_subject(d.cadence, d.period_key, d.window_end, n)
                    print(f"{did}: re-rendered ({n} items)")
    elif args.cmd == "admin-user":
        import getpass
        import secrets
        import sys
        from pathlib import Path

        from .core.passwords import hash_password

        if args.password_stdin:
            pw = sys.stdin.readline().rstrip("\n")
        else:
            pw = getpass.getpass("New admin password: ")
            if getpass.getpass("Repeat it: ") != pw:
                print("Passwords differ; nothing changed.")
                return 1
        if len(pw) < 10:
            print("Use at least 10 characters; nothing changed.")
            return 1
        env = Path(args.env_file)
        lines = env.read_text(encoding="utf-8").splitlines() if env.exists() else []
        values = {
            "BSEMC_ADMIN_USERNAME": args.username.strip(),
            "BSEMC_ADMIN_PASSWORD_HASH": hash_password(pw),
        }
        if not any(ln.startswith("BSEMC_SESSION_SECRET=") and ln.split("=", 1)[1] for ln in lines):
            values["BSEMC_SESSION_SECRET"] = secrets.token_urlsafe(32)
        kept = [ln for ln in lines if ln.split("=", 1)[0].strip() not in values]
        env.write_text("\n".join([*kept, *(f"{k}={v}" for k, v in values.items())]) + "\n", encoding="utf-8")
        env.chmod(0o600)
        print(f"Admin user {args.username!r} saved to {env}. Restart the API (make up) to apply.")
    elif args.cmd in ("import-tickers", "export-tickers"):
        from pathlib import Path

        from sqlalchemy import select

        from .delivery.models import Watchlist
        from .delivery.tickers import export_tickers, import_tickers

        with session_scope() as s:
            wl = s.scalars(select(Watchlist).where(Watchlist.slug == args.watchlist)).first()
            if wl is None:
                print(f"no watchlist {args.watchlist}")
                return 1
            if args.cmd == "export-tickers":
                print(export_tickers(s, wl), end="")
                return 0
            report = import_tickers(s, wl, Path(args.path).read_text(encoding="utf-8"), args.replace)
            for k in ("added", "updated", "removed", "unknown", "invalid"):
                for x in getattr(report, k):
                    print(f"{k:8} {x}")
            if report.unknown:
                print("Unknown securities need names and exposures in data/registry/knowledge.yaml first.")
    elif args.cmd == "monthly":
        from datetime import date as _date
        from datetime import timedelta as _td
        from pathlib import Path

        from .core.clock import utcnow
        from .llm.client import default_llm
        from .monthly import build_monthly

        if args.month:
            y, m = map(int, args.month.split("-"))
            month = _date(y, m, 1)
        else:
            month = (utcnow().date().replace(day=1) - _td(days=1)).replace(day=1)
        with session_scope() as s:
            mres = build_monthly(
                s, args.watchlist, month, None if args.no_llm else default_llm(), args.preview
            )
            print(f"{mres.digest.id}: {mres.digest.subject} ({mres.digest.status})")
            if args.out:
                Path(args.out).write_text(mres.digest.html, encoding="utf-8")
    elif args.cmd == "universe-refresh":
        from pathlib import Path

        from .universe.service import refresh

        with session_scope() as s:
            xlsx = Path(args.file).read_bytes() if args.file else None
            ur = refresh(s, args.top, args.fundamentals, xlsx, get_settings().user_agent)
            print(
                f"as of {ur.as_of}: {ur.members} members; priced {ur.with_metrics} "
                f"({ur.missing} without a confirmed symbol); valuations for {ur.with_fundamentals}"
            )
    elif args.cmd == "expire":
        from .core.clock import utcnow
        from .delivery.digest import expire_unsent

        with session_scope() as s:
            print(f"{expire_unsent(s, utcnow())} briefing(s) expired")
    elif args.cmd == "resolve":
        from .knowledge.service import resolve_security

        with session_scope() as s:
            for sec in resolve_security(s, args.code, args.mic):
                print(f"{sec.mic}:{sec.local_code}  {sec.name}  ({sec.kind}, {sec.currency})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
