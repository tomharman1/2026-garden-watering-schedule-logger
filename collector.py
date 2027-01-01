"""Saves Hydrawise watering history to Supabase. Safe to run repeatedly.

Run:  python collector.py [--days 30]

Needs HYDRAWISE_USER, HYDRAWISE_PASSWORD, SUPABASE_URL and SUPABASE_SECRET_KEY
in the environment. Saved runs keep their GPM; only their meter reading and
status are refreshed. It also records zone and schedule settings when they change.
It only reads from Hydrawise; it never starts, stops or suspends anything.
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

# Leave very recent runs for the next collection, in case Hydrawise is still
# filling in their details.
SETTLE_TIME = timedelta(hours=1)

GALLONS_PER_LITRE = 0.264172


class RawHydrawise(ReadOnlyHydrawise):
    """Keeps the last response as Hydrawise sent it. pydrawise replaces missing
    values with defaults, which would turn "no meter reading" into 0 gallons."""

    raw: dict

    async def _query(self, *args, **kwargs):
        self.raw = await super()._query(*args, **kwargs)
        return self.raw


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


def metered_gallons(usage: dict | None) -> float | None:
    """Converts a run's reported water usage to gallons, or None if there is none."""
    if not usage or usage.get("value") is None:
        return None
    unit = (usage.get("unit") or "").strip().lower()
    if unit.startswith("gal"):
        return round(usage["value"], 2)
    if unit in ("l", "liter", "liters", "litre", "litres"):
        return round(usage["value"] * GALLONS_PER_LITRE, 2)
    # Keep collecting: the run matters more, and a later collection can add this.
    print(f"WARNING  ignored a meter reading with an unknown unit: {unit!r}")
    return None


async def fetch(user: str, password: str, days: int) -> list[dict]:
    """Returns each controller with its finished runs, meter readings and settings."""
    client = RawHydrawise(Auth(user, password))
    # Sensors are skipped because one returns a null status, which fails to parse.
    controllers = await client.get_controllers(fetch_sensors=False)
    if not controllers:
        raise RuntimeError("Signed in to Hydrawise, but no controllers found.")
    raw_controllers = {c["id"]: c for c in client.raw["me"]["controllers"]}

    end = datetime.now()
    result = []
    for controller in controllers:
        report = await client.get_watering_report(controller, end - timedelta(days=days), end)
        raw_runs = [e["runEvent"] for e in client.raw["controller"]["reports"]["watering"]]
        raw = raw_controllers[controller.id]
        result.append({
            "controller": controller,
            "runs": [e.run_event for e in report if e.run_event.reported_end_time <= end - SETTLE_TIME],
            "metered": {r["id"]: metered_gallons(r.get("reportedWaterUsage")) for r in raw_runs if r},
            "start_times": raw.get("permittedProgramStartTimes"),
            "zone_settings": {z["id"]: z["wateringSettings"] for z in raw.get("zones") or []},
        })
    return result


def record_changes(db: Supabase, table: str, key: str, column: str, values: dict, now: datetime):
    """Adds a history row for each value that differs from the last one saved.
    Returns ({id: [(effective_from, value), ...] oldest first}, number added)."""
    history: dict[int, list] = {}
    # Newest first, so the latest entries always fit within the API's row limit.
    for row in reversed(db.select(table, select="*", order="effective_from.desc")):
        history.setdefault(row[key], []).append(
            (datetime.fromisoformat(row["effective_from"]), row[column])
        )
    changes = []
    for id_, value in values.items():
        entries = history.setdefault(id_, [])
        if not entries or entries[-1][1] != value:
            entries.append((now, value))
            changes.append({key: id_, "effective_from": now.isoformat(), column: value})
    db.upsert(table, changes, key=f"{key},effective_from", overwrite=False)
    return history, len(changes)


def save(db: Supabase, fetched: list[dict], now: datetime) -> None:
    current, removed, all_runs = {}, {}, []
    metered, zone_settings, controller_settings = {}, {}, {}
    for item in fetched:
        controller = item["controller"]
        for zone in controller.zones:
            current[zone.id] = zone_row(controller, zone, now)
        for run in item["runs"]:
            if not run.id:
                raise RuntimeError("Hydrawise returned a run without an ID.")
            if run.zone.id not in current:  # deleted from the controller since
                removed[run.zone.id] = zone_row(controller, run.zone, now)
        all_runs += item["runs"]
        metered |= item["metered"]
        zone_settings |= item["zone_settings"]
        controller_settings[controller.id] = {"permittedProgramStartTimes": item["start_times"]}

    # A new controller has no household, so nobody can see it until one is set.
    controllers = [{"id": i["controller"].id, "name": i["controller"].name} for i in fetched]
    db.upsert("controllers", controllers, key="id", overwrite=True)
    db.upsert("zones", list(current.values()), key="id", overwrite=True)
    db.upsert("zones", list(removed.values()), key="id", overwrite=False)

    gpms = {id_: parse_gpm(zone["name"]) for id_, zone in (current | removed).items()}
    for id_, gpm in gpms.items():
        if gpm is None:
            print(f"WARNING  no clear GPM in zone name: {(current | removed)[id_]['name']}")
    gpm_history, gpm_changes = record_changes(db, "zone_gpm_history", "zone_id", "gpm", gpms, now)
    _, zone_changes = record_changes(
        db, "zone_settings_history", "zone_id", "settings", zone_settings, now)
    _, controller_changes = record_changes(
        db, "controller_settings_history", "controller_id", "settings", controller_settings, now)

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
            "gpm": gpm_at(gpm_history[run.zone.id], started),
            "metered_gallons": metered.get(run.id),
        }
    added = db.upsert("runs", list(rows.values()), key="id", overwrite=False)

    # Meter readings can arrive after the run, so refresh them on saved runs.
    # GPM is left out, which keeps the value saved with the run.
    with_reading = [
        {k: v for k, v in row.items() if k != "gpm"}
        for row in rows.values() if row["metered_gallons"] is not None
    ]
    db.upsert("runs", with_reading, key="id", overwrite=True)

    print(f"OK  {len(current)} zones, {gpm_changes} GPM changes")
    print(f"OK  {zone_changes} zone and {controller_changes} controller settings changes")
    print(f"OK  {len(rows)} runs fetched, {added} new")
    nonzero = sum(1 for row in with_reading if row["metered_gallons"])
    print(f"OK  {len(with_reading)} runs with a meter reading, {nonzero} above zero")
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
