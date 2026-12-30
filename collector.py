"""Saves Hydrawise watering history to Supabase. Safe to run repeatedly.

Run:  python collector.py [--days 30]

Needs HYDRAWISE_USER, HYDRAWISE_PASSWORD, SUPABASE_URL and SUPABASE_SECRET_KEY
in the environment. Runs already saved are left untouched. It only reads from
Hydrawise; it never starts, stops or suspends anything.
"""
import argparse
import asyncio
import os
import sys
from datetime import UTC, datetime, timedelta

import requests

# Import this before pydrawise: it sets up the certificates.
from hydrawise_poc import ReadOnlyHydrawise, parse_gpm, positive_int
from pydrawise import Auth

ENV_VARS = ["HYDRAWISE_USER", "HYDRAWISE_PASSWORD", "SUPABASE_URL", "SUPABASE_SECRET_KEY"]
BATCH_SIZE = 500

# Runs are never updated once saved, so leave very recent ones for the next
# collection in case Hydrawise is still filling in their details.
SETTLE_TIME = timedelta(hours=1)


class Supabase:
    """The few database calls the collector needs, over Supabase's REST API."""

    def __init__(self, url: str, key: str) -> None:
        self._base = url.rstrip("/") + "/rest/v1/"
        self._session = requests.Session()
        self._session.headers["apikey"] = key

    def _request(self, method: str, table: str, **kwargs) -> list[dict]:
        response = self._session.request(method, self._base + table, timeout=30, **kwargs)
        if not response.ok:
            raise RuntimeError(f"Supabase {table}: HTTP {response.status_code} {response.text[:300]}")
        return response.json()

    def select(self, table: str, **params) -> list[dict]:
        return self._request("GET", table, params=params)

    def upsert(self, table: str, rows: list[dict], key: str, overwrite: bool) -> int:
        """Saves rows and returns how many were written. Existing rows are
        replaced if overwrite is set, and otherwise left alone."""
        resolution = "merge" if overwrite else "ignore"
        written = 0
        for i in range(0, len(rows), BATCH_SIZE):
            written += len(self._request(
                "POST", table,
                params={"on_conflict": key, "select": key},
                headers={"Prefer": f"resolution={resolution}-duplicates,return=representation"},
                json=rows[i:i + BATCH_SIZE],
            ))
        return written


def utc(local: datetime) -> datetime:
    """Converts pydrawise's times, which are in this computer's zone, to UTC."""
    return local.astimezone(UTC)


def zone_row(controller, zone, now: datetime) -> dict:
    return {
        "id": zone.id,
        "controller_id": controller.id,
        "controller_name": controller.name,
        "number": zone.number.value,
        "name": zone.name,
        "updated_at": now.isoformat(),
    }


def gpm_at(entries: list[tuple[datetime, float | None]], when: datetime) -> float | None:
    """Returns the GPM in effect at a time. Entries are sorted oldest first;
    runs older than the first entry use that entry."""
    gpm = entries[0][1]
    for effective_from, value in entries:
        if effective_from <= when:
            gpm = value
    return gpm


async def fetch(user: str, password: str, days: int):
    """Returns [(controller, finished runs)] from Hydrawise."""
    client = ReadOnlyHydrawise(Auth(user, password))
    # Sensors are skipped because one returns a null status, which fails to parse.
    controllers = await client.get_controllers(fetch_sensors=False)
    if not controllers:
        raise RuntimeError("Signed in to Hydrawise, but no controllers found.")
    end = datetime.now()
    result = []
    for controller in controllers:
        report = await client.get_watering_report(controller, end - timedelta(days=days), end)
        runs = [e.run_event for e in report if e.run_event.reported_end_time <= end - SETTLE_TIME]
        result.append((controller, runs))
    return result


def save(db: Supabase, fetched, now: datetime) -> None:
    current, removed, all_runs = {}, {}, []
    for controller, runs in fetched:
        for zone in controller.zones:
            current[zone.id] = zone_row(controller, zone, now)
        for run in runs:
            if not run.id:
                raise RuntimeError("Hydrawise returned a run without an ID.")
            if run.zone.id not in current:  # deleted from the controller since
                removed[run.zone.id] = zone_row(controller, run.zone, now)
        all_runs += runs

    db.upsert("zones", list(current.values()), key="id", overwrite=True)
    db.upsert("zones", list(removed.values()), key="id", overwrite=False)

    history: dict[int, list] = {}
    for row in db.select("zone_gpm_history", select="*", order="effective_from.asc"):
        history.setdefault(row["zone_id"], []).append(
            (datetime.fromisoformat(row["effective_from"]), row["gpm"])
        )
    changes = []
    for zone in [*current.values(), *removed.values()]:
        entries = history.setdefault(zone["id"], [])
        # A removed zone's name can't change any more, so record it only once.
        if entries and zone["id"] in removed:
            continue
        gpm = parse_gpm(zone["name"])
        if not entries or entries[-1][1] != gpm:
            entries.append((now, gpm))
            changes.append({"zone_id": zone["id"], "effective_from": now.isoformat(), "gpm": gpm})
        if gpm is None:
            print(f"WARNING  no clear GPM in zone name: {zone['name']}")
    db.upsert("zone_gpm_history", changes, key="zone_id,effective_from", overwrite=False)

    rows = {}
    for run in all_runs:
        started = utc(run.reported_start_time)
        rows[run.id] = {
            "id": run.id,
            "zone_id": run.zone.id,
            "started_at": started.isoformat(),
            "ended_at": utc(run.reported_end_time).isoformat(),
            "duration_seconds": round(run.reported_duration.total_seconds()),
            "status": run.reported_status.label,
            "gpm": gpm_at(history[run.zone.id], started),
        }
    added = db.upsert("runs", list(rows.values()), key="id", overwrite=False)

    print(f"OK  {len(current)} zones, {len(changes)} GPM changes")
    print(f"OK  {len(rows)} runs fetched, {added} new")
    if rows:
        print(f"    Earliest run fetched: {min(r['started_at'] for r in rows.values())}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Save Hydrawise watering history to Supabase.")
    parser.add_argument("--days", type=positive_int, default=30, help="days of history (default 30)")
    args = parser.parse_args()

    if missing := [name for name in ENV_VARS if not os.environ.get(name)]:
        sys.exit(f"Missing environment variables: {', '.join(missing)}")
    user, password, url, key = (os.environ[name] for name in ENV_VARS)

    fetched = asyncio.run(fetch(user, password, args.days))
    save(Supabase(url, key), fetched, datetime.now(UTC))


if __name__ == "__main__":
    try:
        main()
    except Exception as err:  # show what failed and exit non-zero
        sys.exit(f"FAILED: {type(err).__name__}: {err}")
