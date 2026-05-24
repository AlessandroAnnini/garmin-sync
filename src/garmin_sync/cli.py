"""
CLI entry points for garmin-sync.

Usage:
  garmin-sync                     # sync yesterday + print report
  garmin-sync 2026-05-20          # sync specific date
  garmin-sync --today             # sync today (data may be incomplete)
  garmin-sync --force             # re-sync, ignoring cache
  garmin-sync backfill 2025-01-01 # backfill from date to yesterday
  garmin-sync backfill --year 2025
  garmin-sync backfill --months 6
  garmin-sync setup <MFA_CODE>    # first-time login with MFA
"""

from __future__ import annotations

import sys
import time
from datetime import date, timedelta


def _sync(target_date: date, force: bool = False) -> str:
    from garmin_sync.client import GarminData
    from garmin_sync.report import generate_report
    from garmin_sync.storage import load, save

    d = target_date.isoformat()

    existing = load(d)
    if existing and not force:
        print(f"[cache] Data for {d} already in DB, using cached.")
        return generate_report(existing)

    print(f"[sync] Fetching Garmin data for {d}...")
    data = GarminData().get_all(target_date)
    save(d, data)
    print("[sync] Saved to DB.")
    return generate_report(data)


def _setup(mfa_code: str | None = None) -> None:
    """First-time MFA login."""
    from garminconnect import Garmin

    from garmin_sync.config import GARMIN_EMAIL, GARMIN_PASSWORD, TOKEN_DIR

    if not GARMIN_EMAIL or not GARMIN_PASSWORD:
        print("❌ Set GARMIN_EMAIL and GARMIN_PASSWORD in .env first.")
        sys.exit(1)

    TOKEN_DIR.mkdir(parents=True, exist_ok=True)

    def prompt_mfa() -> str:
        if mfa_code:
            print(f"[mfa] Using code: {mfa_code}")
            return mfa_code
        return input("MFA code: ")

    client = Garmin(email=GARMIN_EMAIL, password=GARMIN_PASSWORD, prompt_mfa=prompt_mfa)
    client.login()

    # Save tokens — attribute probing for garminconnect 0.3.x
    for attr in ("garth", "_garth", "client"):
        obj = getattr(client, attr, None)
        if obj and hasattr(obj, "dump"):
            obj.dump(str(TOKEN_DIR))
            print(f"✅ Token saved via client.{attr}.dump()")
            break

    print(f"Display name: {client.get_full_name()}")
    print("✅ Login completed successfully!")


def _backfill(args: list[str]) -> None:
    """Backfill historical data for a date range."""
    from garmin_sync.client import GarminData
    from garmin_sync.storage import load, save

    today = date.today()
    yesterday = today - timedelta(days=1)
    force = "--force" in args
    args = [a for a in args if a != "--force"]

    if "--year" in args:
        year = int(args[args.index("--year") + 1])
        start, end = date(year, 1, 1), min(date(year, 12, 31), yesterday)
    elif "--months" in args:
        months = int(args[args.index("--months") + 1])
        start, end = today - timedelta(days=months * 30), yesterday
    elif len(args) == 2:
        start, end = date.fromisoformat(args[0]), date.fromisoformat(args[1])
    elif len(args) == 1:
        start, end = date.fromisoformat(args[0]), yesterday
    else:
        start, end = today - timedelta(days=365), yesterday

    total = (end - start).days + 1
    print(f"📅 Backfill {start} → {end} ({total} days)")

    garmin = GarminData()
    fetched = skipped = errors = 0

    d = start
    while d <= end:
        d_str = d.isoformat()
        if load(d_str) and not force:
            skipped += 1
            d += timedelta(days=1)
            continue
        try:
            data = garmin.get_all(d)
            save(d_str, data)
            fetched += 1
            steps = data.get("steps", "?")
            bb = data.get("body_battery_lowest", "?")
            acts = len(data.get("activities", []))
            print(f"  ✅ {d_str} — steps: {steps}, BB low: {bb}, activities: {acts}")
        except Exception as e:
            errors += 1
            print(f"  ❌ {d_str} — {e}")

        time.sleep(2 if fetched % 10 == 0 and fetched > 0 else 0.5)
        d += timedelta(days=1)

    print(f"\n✅ Done: {fetched} fetched, {skipped} cached, {errors} errors")


def main() -> None:
    """CLI entry point (installed as ``garmin-sync``)."""
    args = sys.argv[1:]

    if not args or args[0].startswith("-") or args[0][:4].isdigit():
        # Sync mode
        force = "--force" in args
        if "--today" in args:
            target = date.today()
        elif args and not args[0].startswith("-"):
            target = date.fromisoformat(args[0])
        else:
            target = date.today() - timedelta(days=1)

        report = _sync(target, force=force)
        print(report)

    elif args[0] == "setup":
        mfa_code = args[1] if len(args) > 1 else None
        _setup(mfa_code)

    elif args[0] == "backfill":
        _backfill(args[1:])

    else:
        print(__doc__)
        sys.exit(1)


if __name__ == "__main__":
    main()
