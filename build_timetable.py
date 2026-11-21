"""Build the app's timetable file from GO Transit's published GTFS feed.

Keeps only Lakeshore East trains that board at Union and stop at Danforth,
grouped by service date.

Usage:
    python3 -I build_timetable.py [--source URL_OR_PATH] [--out PATH]
"""

import argparse
import csv
import datetime
import io
import json
import urllib.request
import zipfile

GO_GTFS_URL = "https://assets.metrolinx.com/raw/upload/Documents/Metrolinx/Open%20Data/GO-GTFS.zip"
LINE = "LE"
FROM_STOP = "UN"
TO_STOP = "DA"


def read_csv(archive, name):
    if name not in archive.namelist():
        return []
    with archive.open(name) as raw:
        yield from csv.DictReader(io.TextIOWrapper(raw, encoding="utf-8-sig"))


def service_dates(archive):
    dates = {}
    for row in read_csv(archive, "calendar.txt"):
        start = datetime.datetime.strptime(row["start_date"], "%Y%m%d").date()
        end = datetime.datetime.strptime(row["end_date"], "%Y%m%d").date()
        weekdays = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]
        day = start
        while day <= end:
            if row[weekdays[day.weekday()]] == "1":
                dates.setdefault(row["service_id"], set()).add(day)
            day += datetime.timedelta(days=1)
    for row in read_csv(archive, "calendar_dates.txt"):
        day = datetime.datetime.strptime(row["date"], "%Y%m%d").date()
        if row["exception_type"] == "1":
            dates.setdefault(row["service_id"], set()).add(day)
        elif row["exception_type"] == "2":
            dates.get(row["service_id"], set()).discard(day)
    return dates


def hhmm(gtfs_time):
    hours, minutes, _ = gtfs_time.split(":")
    return f"{int(hours):02d}:{minutes}"


def minutes(hhmm_time):
    hours, mins = hhmm_time.split(":")
    return int(hours) * 60 + int(mins)


def build(archive):
    routes = {r["route_id"] for r in read_csv(archive, "routes.txt") if r["route_short_name"] == LINE}
    trips = {r["trip_id"]: r["service_id"] for r in read_csv(archive, "trips.txt") if r["route_id"] in routes}

    stops = {}
    for row in read_csv(archive, "stop_times.txt"):
        if row["trip_id"] in trips and row["stop_id"] in (FROM_STOP, TO_STOP):
            stops.setdefault(row["trip_id"], {})[row["stop_id"]] = row

    dates = service_dates(archive)
    days = {}
    for trip_id, found in stops.items():
        board, alight = found.get(FROM_STOP), found.get(TO_STOP)
        if not board or not alight:
            continue
        if int(board["stop_sequence"]) >= int(alight["stop_sequence"]):
            continue
        if board["pickup_type"] == "1" or alight["drop_off_type"] == "1":
            continue
        trip = {"d": hhmm(board["departure_time"]), "a": hhmm(alight["arrival_time"])}
        for day in dates.get(trips[trip_id], ()):
            days.setdefault(day.isoformat(), []).append(trip)

    for key in days:
        unique = {(t["d"], t["a"]) for t in days[key]}
        days[key] = [{"d": d, "a": a} for d, a in sorted(unique, key=lambda t: minutes(t[0]))]

    feed_info = next(iter(read_csv(archive, "feed_info.txt")), {})
    all_dates = sorted(day for ds in dates.values() for day in ds)
    first_day = feed_info.get("feed_start_date") or all_dates[0].strftime("%Y%m%d")
    last_day = feed_info.get("feed_end_date") or all_dates[-1].strftime("%Y%m%d")
    return {
        "version": 1,
        "line": LINE,
        "from": FROM_STOP,
        "to": TO_STOP,
        "feedVersion": feed_info.get("feed_version", ""),
        "firstDay": datetime.datetime.strptime(first_day, "%Y%m%d").date().isoformat(),
        "lastDay": datetime.datetime.strptime(last_day, "%Y%m%d").date().isoformat(),
        "generated": datetime.datetime.now(datetime.timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z"),
        "days": dict(sorted(days.items())),
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", default=GO_GTFS_URL)
    parser.add_argument("--out", default="timetable.json")
    args = parser.parse_args()

    if args.source.startswith("http"):
        with urllib.request.urlopen(args.source, timeout=120) as response:
            data = response.read()
    else:
        with open(args.source, "rb") as f:
            data = f.read()

    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        timetable = build(archive)

    if not timetable["days"]:
        raise SystemExit("No Union to Danforth trains found. Refusing to write an empty timetable.")

    try:
        with open(args.out) as f:
            existing = json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        existing = None
    if existing and {**existing, "generated": None} == {**timetable, "generated": None}:
        print("Timetable unchanged.")
        return

    with open(args.out, "w") as f:
        json.dump(timetable, f, indent=1)
        f.write("\n")

    first, last = next(iter(timetable["days"])), list(timetable["days"])[-1]
    print(f"Wrote {len(timetable['days'])} days ({first} to {last}) to {args.out}")


if __name__ == "__main__":
    main()
