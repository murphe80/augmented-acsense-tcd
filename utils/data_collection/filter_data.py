"""Build daily accelerometer and GPS datasets from bucket JSON sessions."""

from __future__ import annotations

import argparse
from contextlib import ExitStack
from datetime import date
import hashlib
import json
from pathlib import Path
import sys
import tempfile


if __package__:
    from .recording import select_sensors
else:
    from recording import select_sensors


COLLECTED = Path(__file__).resolve().parents[2] / "data" / "collected"
DEFAULT_INPUT = COLLECTED / "raw"
DEFAULT_OUTPUT = COLLECTED / "filtered"


def parse_date(value: str) -> date:
    try:
        day = date.fromisoformat(value)
        if day.isoformat() != value:
            raise ValueError
        return day
    except ValueError as exc:
        raise argparse.ArgumentTypeError("Use a valid date in YYYY-MM-DD format") from exc


class JsonArrayWriter:
    """Write a JSON object containing an array without accumulating a whole day."""

    def __init__(self, path: Path, metadata: dict, array_key: str):
        self.handle = path.open("w", encoding="utf-8")
        self.handle.write(json.dumps(metadata, ensure_ascii=False)[:-1])
        self.handle.write(", " + json.dumps(array_key) + ": [\n")
        self.count = 0

    def append(self, item: dict) -> None:
        self._separator()
        json.dump(item, self.handle, ensure_ascii=False, separators=(",", ":"))

    def _separator(self) -> None:
        if self.count:
            self.handle.write(",\n")
        self.count += 1

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        try:
            self.handle.write("\n]}\n")
        finally:
            self.handle.close()


def build_day(day_dir: Path, staging: Path) -> dict:
    """Build into a temporary directory, holding only one source file at a time."""
    files = sorted(p for p in day_dir.rglob("*") if p.is_file() and p.suffix.lower() == ".json")
    if not files:
        raise ValueError(f"No bucket JSON sessions found in {day_dir}")
    (staging / "sensors").mkdir()
    manifest = {
        "date": day_dir.name, "sessions": 0, "payload_records": 0,
        "sources": [], "sensors": {},
    }
    writers = {}
    with ExitStack() as stack:
        combined = stack.enter_context(JsonArrayWriter(
            staging / "combined.json", {"date": day_dir.name}, "sessions"
        ))

        def append_record(sensor, entry):
            if sensor not in writers:
                relative_path = f"sensors/{sensor}.json"
                writers[sensor] = stack.enter_context(JsonArrayWriter(
                    staging / relative_path, {"date": day_dir.name, "sensor": sensor}, "records"
                ))
                manifest["sensors"][sensor] = {"file": relative_path, "records": 0}
            writers[sensor].append(entry)
            manifest["sensors"][sensor]["records"] += 1
            manifest["payload_records"] += 1

        for path in files:
            source_file = path.relative_to(day_dir).as_posix()
            raw = path.read_bytes()
            session = select_sensors(json.loads(raw.decode("utf-8-sig")))
            if not session["payload"]:
                continue
            combined.append({"source_file": source_file, "data": session})
            manifest["sessions"] += 1
            manifest["sources"].append({
                "file": source_file, "sha256": hashlib.sha256(raw).hexdigest(),
                "payload_records": len(session["payload"]),
            })
            metadata = {key: value for key, value in session.items() if key != "payload"}
            for payload_index, record in enumerate(session["payload"]):
                context = f"{source_file} payload[{payload_index}]"
                if not isinstance(record, dict) or not isinstance(record.get("name"), str):
                    raise ValueError(f"{context}: expected a sensor record with a string name")
                sensor = record["name"]
                entry = {
                    "source_file": source_file, "payload_index": payload_index,
                    "session_metadata": metadata, "record": record,
                }
                append_record(sensor, entry)
    (staging / "manifest.json").write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    return manifest


def process_day(day_dir: Path, output_dir: Path, *, overwrite: bool = False) -> dict:
    """Publish only complete days; retain the previous output if building fails."""
    parse_date(day_dir.name)
    destination = output_dir / day_dir.name
    if destination.is_symlink() or (destination.exists() and not destination.is_dir()):
        raise ValueError(f"Output must be a normal directory: {destination}")
    if destination.exists() and not overwrite:
        raise FileExistsError(f"{destination} already exists; use --overwrite to rebuild it")
    output_dir.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=f".{day_dir.name}-", dir=output_dir) as temporary:
        workspace = Path(temporary)
        staging = workspace / "new"
        staging.mkdir()
        manifest = build_day(day_dir, staging)
        previous = workspace / "previous"
        if destination.exists():
            destination.rename(previous)
        try:
            staging.rename(destination)
        except OSError:
            if previous.exists():
                previous.rename(destination)
            raise
        # TemporaryDirectory removes the previous generated output on success.
    return manifest


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input-dir", type=Path, default=DEFAULT_INPUT,
                        help="Root containing YYYY-MM-DD folders (default: data/collected/raw)")
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT,
                        help="Output root (default: data/collected/filtered)")
    parser.add_argument("--date", type=parse_date, help="Process only YYYY-MM-DD (default: all days)")
    parser.add_argument("--overwrite", action="store_true", help="Rebuild existing daily outputs")
    args = parser.parse_args(argv)
    input_dir = args.input_dir.expanduser().resolve()
    output_dir = args.output_dir.expanduser().resolve()
    if input_dir.is_relative_to(output_dir) or output_dir.is_relative_to(input_dir):
        parser.error("Input and output directories must be separate, non-nested directories")
    if not input_dir.is_dir():
        parser.error(f"Input directory does not exist: {input_dir}")
    if args.date:
        days = [input_dir / args.date.isoformat()]
        if not days[0].is_dir():
            parser.error(f"No raw data directory for {args.date}")
    else:
        days = []
        for path in sorted(input_dir.iterdir()):
            if path.is_dir():
                try:
                    parse_date(path.name)
                except argparse.ArgumentTypeError:
                    continue
                days.append(path)
    if not days:
        parser.error(f"No dated data directories found in {input_dir}")
    try:
        for day_dir in days:
            result = process_day(day_dir, output_dir, overwrite=args.overwrite)
            print(f"{day_dir.name}: {result['sessions']} files, "
                  f"{result['payload_records']} records, {len(result['sensors'])} sensors "
                  f"-> {output_dir / day_dir.name}", flush=True)
    except (OSError, ValueError) as exc:
        print(f"Restructuring failed: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
