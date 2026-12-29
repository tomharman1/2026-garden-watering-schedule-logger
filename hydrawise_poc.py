"""Read-only Hydrawise client: exports watering history to CSV (via pydrawise).

Setup:  python3.13 -m venv .venv313 && .venv313/bin/pip install pydrawise certifi
Run:    .venv313/bin/python hydrawise_poc.py [--days 30] [--out-dir .]

Reads HYDRAWISE_USER and HYDRAWISE_PASSWORD from the environment, or prompts.

Writes two files, named for the dates they cover:
  watering_runs_<from>_<to>.csv     one row per run
  watering_by_zone_<from>_<to>.csv  one row per zone, with totals

Gallons are estimates: run minutes x the GPM written in the zone's name, e.g.
"Front lawn 2.5 GPM" or "Front lawn (GPM: 2.5)". If a name has no clear GPM,
gallons are left blank rather than guessed. Times are this computer's local time.

Only calls get_* methods: it never starts, stops or suspends anything.
"""
import argparse
import asyncio
import csv
import os
import re
import sys
from datetime import datetime, timedelta
from getpass import getpass
from pathlib import Path

import certifi

# Must be set before pydrawise is imported: aiohttp loads certificates on import.
os.environ.setdefault("SSL_CERT_FILE", certifi.where())

from pydrawise import Auth, Hydrawise  # noqa: E402

NUMBER = r"(\d+(?:\.\d+)?|\.\d+)"
GPM_LABELLED = re.compile(rf"\bGPM\s*[:=]\s*{NUMBER}", re.IGNORECASE)
GPM_AFTER = re.compile(rf"(?<![\d./]){NUMBER}\s*GPM\b", re.IGNORECASE)
GPM_BEFORE = re.compile(rf"\bGPM\s*{NUMBER}", re.IGNORECASE)

RUN_FIELDS = [
    "controller", "zone_number", "zone", "start", "end",
    "minutes", "gpm", "estimated_gallons", "status",
]
ZONE_FIELDS = [
    "controller", "zone_number", "zone", "runs",
    "total_minutes", "gpm", "estimated_gallons",
]


class ReadOnlyHydrawise(Hydrawise):
    """Refuses every mutation, so no code path can change the controller."""

    async def _mutation(self, *args, **kwargs):
        raise RuntimeError("Blocked: this client is read-only.")


def parse_gpm(name: str) -> float | None:
    """Returns the GPM in a zone name, or None if it is missing or ambiguous."""
    if labelled := GPM_LABELLED.findall(name):
        found = labelled
    else:
        # "Zone 3 GPM 1.5" matches both ways round, so it counts as ambiguous.
        found = GPM_AFTER.findall(name) + GPM_BEFORE.findall(name)
    values = {float(v) for v in found}
    return values.pop() if len(values) == 1 else None


def build_rows(controller, report) -> tuple[list[dict], list[dict]]:
    """Returns (run rows, zone rows) for one controller."""
    totals = {}

    def add_zone(zone):
        totals[zone.id] = {
            "controller": controller.name,
            "zone_number": zone.number.value,
            "zone": zone.name,
            "gpm": parse_gpm(zone.name),
            "runs": 0,
            "seconds": 0.0,
        }

    for zone in controller.zones:
        add_zone(zone)

    def gallons(seconds, gpm):
        return "" if gpm is None else round(seconds / 60 * gpm, 2)

    def shown(gpm):
        return "" if gpm is None else gpm

    run_rows = []
    events = [e.run_event for e in report if e.run_event]
    for run in sorted(events, key=lambda r: r.reported_start_time or datetime.min):
        if run.zone.id not in totals:  # a zone since removed from the controller
            add_zone(run.zone)
        total = totals[run.zone.id]
        seconds = run.reported_duration.total_seconds()
        total["runs"] += 1
        total["seconds"] += seconds
        run_rows.append({
            "controller": controller.name,
            "zone_number": total["zone_number"],
            "zone": total["zone"],
            "start": run.reported_start_time or "",
            "end": run.reported_end_time or "",
            "minutes": round(seconds / 60, 2),
            "gpm": shown(total["gpm"]),
            "estimated_gallons": gallons(seconds, total["gpm"]),
            "status": run.reported_status.label,
        })

    zone_rows = [
        {
            "controller": t["controller"],
            "zone_number": t["zone_number"],
            "zone": t["zone"],
            "runs": t["runs"],
            "total_minutes": round(t["seconds"] / 60, 2),
            "gpm": shown(t["gpm"]),
            "estimated_gallons": gallons(t["seconds"], t["gpm"]),
        }
        for t in sorted(totals.values(), key=lambda t: t["zone_number"])
    ]
    return run_rows, zone_rows


def write_csv(path: Path, fields: list[str], rows: list[dict]) -> None:
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)
    print(f"OK  wrote {len(rows)} rows to {path}")


def positive_int(text: str) -> int:
    value = int(text)
    if value < 1:
        raise argparse.ArgumentTypeError("must be 1 or more")
    return value


async def main() -> None:
    parser = argparse.ArgumentParser(description="Export Hydrawise watering history to CSV.")
    parser.add_argument("--days", type=positive_int, default=30, help="days of history (default 30)")
    parser.add_argument("--out-dir", type=Path, default=Path("."), help="folder for the CSV files")
    args = parser.parse_args()

    user = os.environ.get("HYDRAWISE_USER") or input("Hydrawise email: ")
    password = os.environ.get("HYDRAWISE_PASSWORD") or getpass("Password: ")
    client = ReadOnlyHydrawise(Auth(user, password))

    # Sensors are skipped because one returns a null status, which fails to parse.
    controllers = await client.get_controllers(fetch_sensors=False)
    if not controllers:
        sys.exit("Signed in, but no controllers found.")

    end = datetime.now()
    start = end - timedelta(days=args.days)
    run_rows, zone_rows = [], []
    for controller in controllers:
        report = await client.get_watering_report(controller, start, end)
        runs, zones = build_rows(controller, report)
        print(f"OK  {controller.name}: {len(zones)} zones, {len(runs)} runs in the last {args.days} days")
        run_rows += runs
        zone_rows += zones

    # Print the GPM read from each name so a misread is easy to spot.
    for z in zone_rows:
        if z["gpm"] == "":
            estimate = "NO CLEAR GPM IN NAME, gallons left blank"
        else:
            estimate = f"{z['gpm']} GPM  ~{z['estimated_gallons']} gal"
        print(f"    {z['zone']}: {z['runs']} runs, {z['total_minutes']} min, {estimate}")
    if run_rows:
        print(f"    Earliest run returned: {min(str(r['start']) for r in run_rows)}")

    args.out_dir.mkdir(parents=True, exist_ok=True)
    span = f"{start:%Y-%m-%d}_{end:%Y-%m-%d}"
    write_csv(args.out_dir / f"watering_runs_{span}.csv", RUN_FIELDS, run_rows)
    write_csv(args.out_dir / f"watering_by_zone_{span}.csv", ZONE_FIELDS, zone_rows)


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except Exception as err:  # show what failed and exit non-zero
        sys.exit(f"FAILED: {type(err).__name__}: {err}")
