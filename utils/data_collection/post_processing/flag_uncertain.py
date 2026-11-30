"""Flag sensor samples outside their quality thresholds.

Run after filter_data.py. Updates record.uncertain in filtered sensor JSON files.
Sampling gaps allow +/-5% of the expected interval: GPS at 1 Hz (0.95-1.05 s)
and accelerometer at 100 Hz (9.5-10.5 ms). Location records also use
horizontalAccuracy and verticalAccuracy, each with its own session P97.5.
"""

import argparse
from collections import defaultdict
from datetime import date
import json
import math
from pathlib import Path
import sys
import tempfile

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

from utils.data_collection.recording import SUPPORTED_SENSORS, session_key


DEFAULT_DATA = Path(__file__).resolve().parents[3] / "data/collected/filtered"
SAMPLING_RATES_HZ = {"location": 1, "accelerometer": 100}
GAP_TOLERANCE = 0.05
ACCURACY_PERCENTILE = 97.5
ACCURACY_FIELDS = ("horizontalAccuracy", "verticalAccuracy")


def percentile_threshold(values, percentile):
    """Linearly interpolate a percentile (rank = percentile / 100 * (n - 1))."""
    if not values:
        return None
    ordered = sorted(values)
    rank = (len(ordered) - 1) * (percentile / 100)
    low, high = math.floor(rank), math.ceil(rank)
    return ordered[low] + (ordered[high] - ordered[low]) * (rank - low)


def usable_accuracy(value):
    return (isinstance(value, (int, float)) and not isinstance(value, bool)
            and math.isfinite(value) and value >= 0)


def annotate(document: dict, sensor: str) -> dict:
    """Recompute flags in place while preserving sample order and other fields.

    Gaps outside the inclusive expected interval +/-5%, or accuracy values
    above P97.5, are flagged. The sample following a short or long gap gets
    the flag; gaps never cross session boundaries. Missing timestamps cannot
    be assessed. Missing/negative accuracy is excluded from its percentile.
    """
    if sensor not in SUPPORTED_SENSORS or not isinstance(document.get("records"), list):
        raise ValueError("Expected an accelerometer/location document with a records array")
    expected_gap_ns = 1_000_000_000 / SAMPLING_RATES_HZ[sensor]
    tolerance_ns = expected_gap_ns * GAP_TOLERANCE
    gap_min_ns = expected_gap_ns - tolerance_ns
    gap_max_ns = expected_gap_ns + tolerance_ns
    groups = defaultdict(list)
    for entry in document["records"]:
        record = entry["record"]
        if record.get("name") != sensor:
            raise ValueError(f"Unexpected sensor: {record.get('name')!r}; expected {sensor}")
        groups[session_key(entry)].append(record)

    report = {}
    for key, records in groups.items():
        for record in records:
            record["uncertain"] = False
        timed = sorted((record for record in records
                        if isinstance(record.get("time"), int)
                        and not isinstance(record["time"], bool) and record["time"] > 0),
                       key=lambda record: record["time"])
        # Compare nanosecond differences to keep exact boundary values inclusive.
        for left, right in zip(timed, timed[1:]):
            gap_ns = right["time"] - left["time"]
            if gap_ns < gap_min_ns or gap_ns > gap_max_ns:
                right["uncertain"] = True
        limits = {}
        if sensor == "location":
            for field in ACCURACY_FIELDS:
                samples = [(record, record.get("values", {}).get(field))
                           for record in records if isinstance(record.get("values"), dict)]
                valid = [(record, value) for record, value in samples if usable_accuracy(value)]
                limit = percentile_threshold([value for _, value in valid], ACCURACY_PERCENTILE)
                limits[field] = limit
                for record, value in valid:
                    if value > limit:
                        record["uncertain"] = True
        report[key] = {"samples": len(records), "uncertain": sum(r["uncertain"] for r in records),
                       "gap_min_seconds": gap_min_ns / 1_000_000_000,
                       "gap_max_seconds": gap_max_ns / 1_000_000_000,
                       "accuracy_p97_5_metres": limits}
    return report


def process_day(day_dir: Path) -> dict:
    """Stage every sensor update before replacing any of the original files."""
    manifest = json.loads((day_dir / "manifest.json").read_text(encoding="utf-8"))
    reports = {}
    with tempfile.TemporaryDirectory(prefix=".uncertainty-", dir=day_dir) as temporary:
        replacements = []
        for sensor, info in manifest["sensors"].items():
            if sensor not in SUPPORTED_SENSORS:
                continue
            path = (day_dir / info["file"]).resolve()
            if not path.is_relative_to(day_dir.resolve()):
                raise ValueError("Sensor file points outside the day directory")
            document = json.loads(path.read_text(encoding="utf-8"))
            reports[sensor] = annotate(document, sensor)
            staged = Path(temporary) / f"{sensor}.json"
            with staged.open("w", encoding="utf-8") as handle:
                json.dump(document, handle, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
                handle.write("\n")
            staged.chmod(path.stat().st_mode & 0o777)
            replacements.append((staged, path))
        for staged, path in replacements:
            staged.replace(path)
    return reports


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, default=DEFAULT_DATA,
                        help="Filtered root containing YYYY-MM-DD directories")
    parser.add_argument("--date", type=date.fromisoformat, help="Process only this day (YYYY-MM-DD)")
    args = parser.parse_args(argv)
    root = args.data_dir.expanduser().resolve()
    if not root.is_dir():
        parser.error(f"Filtered directory not found: {root}")
    days = []
    for path in sorted(root.iterdir()):
        try:
            valid = date.fromisoformat(path.name).isoformat() == path.name
        except ValueError:
            valid = False
        if valid and (path / "manifest.json").is_file() and (args.date is None or path.name == args.date.isoformat()):
            days.append(path)
    if not days:
        parser.error("No matching filtered days found")
    try:
        for day in days:
            reports = process_day(day)
            for sensor, sessions in reports.items():
                total = sum(item["samples"] for item in sessions.values())
                flagged = sum(item["uncertain"] for item in sessions.values())
                print(f"{day.name} {sensor}: {flagged}/{total} uncertain samples across {len(sessions)} sessions", flush=True)
    except (OSError, ValueError, KeyError, TypeError) as exc:
        print(f"Post-processing failed: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
