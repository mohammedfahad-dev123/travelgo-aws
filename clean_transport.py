# clean_transport.py
# Cleans the raw datasets into one standard format.
# Output: processed/transport.jsonl (for the app), transport.csv, airports_in.csv, schema.json
import ast
import csv
import json
from collections import defaultdict
from datetime import datetime
from pathlib import Path

RAW = Path("datasets")
OUT = Path("processed")
RUPEES_PER_KM = 1.5  # estimated bus fare rate

# Station codes mapped to the city a traveller searches for.
# Check these against your data; add more codes as needed.
STATION_CITY = {
    "HYB": "Hyderabad", "SC": "Hyderabad", "KCG": "Hyderabad",
    "SBC": "Bangalore", "YPR": "Bangalore", "BNC": "Bangalore",
    "MAS": "Chennai", "MS": "Chennai",
    "NDLS": "Delhi", "DLI": "Delhi",
    "CSMT": "Mumbai", "BCT": "Mumbai", "LTT": "Mumbai",
}

DAYS = [("Mon", "trainRunsOnMon"), ("Tue", "trainRunsOnTue"), ("Wed", "trainRunsOnWed"),
        ("Thu", "trainRunsOnThu"), ("Fri", "trainRunsOnFri"), ("Sat", "trainRunsOnSat"),
        ("Sun", "trainRunsOnSun")]

FIELDS = ["mode", "operator", "train_number", "fare_class", "source", "destination",
          "source_station", "destination_station", "departure", "arrival", "duration_min",
          "distance_km", "days_operating", "price", "price_source", "details",
          "data_year", "source_dataset"]


def make(**kw):
    """Build one record with every field present (missing ones are null)."""
    row = {f: None for f in FIELDS}
    row.update(kw)
    return row


def minutes(hhmm, day):
    """Convert 'HH:MM' plus day count into minutes from the start of day 1."""
    if not hhmm or hhmm == "--":
        return None
    h, m = hhmm.split(":")
    return (int(day) - 1) * 1440 + int(h) * 60 + int(m)


def load_fares():
    """Return {(train, from_code, to_code): {class: lowest_fare}}."""
    by_pair = defaultdict(dict)
    with open(RAW / "trains" / "price_data.csv", encoding="utf-8",
              errors="ignore", newline="") as f:
        for r in csv.DictReader(f):
            try:
                fare = float(r["totalFare"])
            except ValueError:
                continue
            if fare <= 0:
                continue
            key = (r["trainNumber"].zfill(5), r["fromStnCode"], r["toStnCode"])
            cls = r["classCode"]
            if cls not in by_pair[key] or fare < by_pair[key][cls]:
                by_pair[key][cls] = fare
    return by_pair


def clean_trains(by_pair):
    with open(RAW / "trains" / "schedules.csv", encoding="utf-8",
              errors="ignore", newline="") as f:
        for r in csv.DictReader(f):
            num = r["trainNumber"].zfill(5)
            try:
                stops = ast.literal_eval(r["stationList"])
            except (ValueError, SyntaxError):
                continue
            days = ",".join(name for name, key in DAYS if r[key] == "Y")
            op_name = r["trainName"].strip().title()

            served = [s for s in stops if s.get("stationCode") in STATION_CITY]
            for i in range(len(served)):
                for j in range(i + 1, len(served)):
                    s1, s2 = served[i], served[j]
                    src = STATION_CITY[s1["stationCode"]]
                    dst = STATION_CITY[s2["stationCode"]]
                    if src == dst:
                        continue
                    dep = minutes(s1.get("departureTime"), s1.get("dayCount", 1))
                    arr = minutes(s2.get("arrivalTime"), s2.get("dayCount", 1))
                    if dep is None or arr is None or arr <= dep:
                        continue
                    try:
                        km = int(s2["distance"]) - int(s1["distance"])
                    except ValueError:
                        km = None
                    dep_s, arr_s = s1["departureTime"], s2["arrivalTime"]
                    fares = by_pair.get((num, s1["stationCode"], s2["stationCode"]), {})
                    for cls, fare in fares.items():
                        yield make(
                            mode="train", operator=op_name, train_number=num,
                            fare_class=cls, source=src, destination=dst,
                            source_station=s1["stationName"].strip().title(),
                            destination_station=s2["stationName"].strip().title(),
                            departure=dep_s, arrival=arr_s, duration_min=arr - dep,
                            distance_km=km, days_operating=days, price=fare,
                            price_source="2023 fare snapshot (price_data.csv)",
                            details=f"{op_name} {num} | {cls} | {dep_s} to {arr_s}",
                            data_year=2023,
                            source_dataset="Indian Railways schedules and fares",
                        )


def clean_buses():
    path = RAW / "bus_atlas" / "india-bus-atlas-main" / "web" / "data" / "india_bus_ev.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    for c in data["corridors"]:
        parts = [p.strip() for p in c["nm"].split("–")]
        if len(parts) != 2 or not all(parts):
            continue
        km = round(c["km"])
        if km <= 0:
            continue
        state = c["st"].replace("-", " ").title()
        yield make(
            mode="bus", operator=f"{state} bus network", fare_class="Bus",
            source=parts[0], destination=parts[1], distance_km=km,
            price=round(km * RUPEES_PER_KM / 10) * 10,
            price_source="Estimated from distance (1.5 INR per km)",
            details=f"{state} bus | {km} km | schedule not in dataset",
            data_year=2026, source_dataset="India Bus Atlas (MIT), built from GTFS feeds",
        )


def clean_airports():
    rows = []
    with open(RAW / "airports" / "airports.csv", encoding="utf-8", newline="") as f:
        for r in csv.DictReader(f):
            if r["iso_country"] != "IN" or not r["iata_code"]:
                continue
            rows.append({
                "iata_code": r["iata_code"].strip().upper(),
                "name": r["name"].strip(),
                "city": r["municipality"].strip().title(),
                "latitude": r["latitude_deg"],
                "longitude": r["longitude_deg"],
                "scheduled_service": r["scheduled_service"],
            })
    with open(OUT / "airports_in.csv", "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)
    return len(rows)


def write_outputs(records):
    with open(OUT / "transport.jsonl", "w", encoding="utf-8") as f:
        for r in records:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    with open(OUT / "transport.csv", "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        w.writeheader()
        w.writerows(records)
    schema = {
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "fields": FIELDS,
        "rules": [
            "One record per bookable option. Missing values are null.",
            "Train prices are 2023 fare snapshots. Bus prices are estimates.",
            "Times are HH:MM local time. duration_min counts across midnight.",
        ],
    }
    (OUT / "schema.json").write_text(json.dumps(schema, indent=2), encoding="utf-8")


def main():
    OUT.mkdir(exist_ok=True)
    trains = list(clean_trains(load_fares()))
    buses = list(clean_buses())
    write_outputs(trains + buses)
    airports = clean_airports()
    print(f"Trains: {len(trains)}  Buses: {len(buses)}  Airports in India: {airports}")
    print("Wrote processed\\transport.jsonl, transport.csv, airports_in.csv, schema.json")


if __name__ == "__main__":
    main()