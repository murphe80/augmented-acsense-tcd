"""Download accelerometer and GPS records from bucket JSON sessions."""

from __future__ import annotations

import argparse
import json
from contextlib import contextmanager
from datetime import date, timedelta
import os
from pathlib import Path
import sys
import tempfile
from typing import TYPE_CHECKING
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from dotenv import load_dotenv

if __package__:
    from .recording import recording_day, select_sensors, session_start_ns
else:
    from recording import recording_day, select_sensors, session_start_ns

if TYPE_CHECKING:
    from google.cloud.storage import Client


DEFAULT_BUCKET = "cycling-data-collection"
DEFAULT_OUTPUT = Path(__file__).resolve().parents[2] / "data" / "collected" / "raw"
DEFAULT_ENV_FILE = Path(__file__).resolve().parents[2] / ".env"


@contextmanager
def authentication_clock_offset(seconds: int):
    """Temporarily shift google-auth's clock in this download process only."""
    if seconds == 0:
        yield
        return

    # google-auth shares this clock for JWT issuance, token expiry, and refresh.
    # Keep it shifted for the entire client lifetime so those agree. This uses
    # a private library helper; the authentication tests cover that integration.
    from google.auth import _helpers

    original_utcnow = _helpers.utcnow
    offset = timedelta(seconds=seconds)
    _helpers.utcnow = lambda: original_utcnow() + offset
    try:
        yield
    finally:
        _helpers.utcnow = original_utcnow


def parse_date(value: str) -> date:
    try:
        parsed = date.fromisoformat(value)
        if parsed.isoformat() != value:
            raise ValueError
        return parsed
    except ValueError as exc:
        raise argparse.ArgumentTypeError("Use a valid date in YYYY-MM-DD format") from exc


def parse_timezone(value: str) -> ZoneInfo:
    try:
        return ZoneInfo(value)
    except (ZoneInfoNotFoundError, ValueError) as exc:
        raise argparse.ArgumentTypeError(f"Unknown timezone: {value}") from exc


def destination_path(output_dir: Path, recording_date: date, object_name: str) -> Path:
    """Preserve object prefixes, rejecting paths that could escape the date folder."""
    parts = object_name.split("/")
    if any(part in ("", ".", "..") for part in parts) or "\\" in object_name:
        raise ValueError(f"Unsafe object path: {object_name!r}")
    root = output_dir.resolve()
    day_dir = root / recording_date.isoformat()
    destination = day_dir.joinpath(*parts)
    if not day_dir.resolve().is_relative_to(root):
        raise ValueError(f"Date folder points outside the output directory: {day_dir}")
    if not destination.resolve().is_relative_to(day_dir.resolve()):
        raise ValueError(f"Object path points outside its date folder: {object_name!r}")
    return destination


def download_data(
    client: Client,
    *,
    bucket: str = DEFAULT_BUCKET,
    output_dir: Path = DEFAULT_OUTPUT,
    selected_date: date | None = None,
    timezone: ZoneInfo | None = None,
    overwrite: bool = False,
) -> tuple[int, int]:
    """Return (downloaded, skipped) counts; propagate failures for a nonzero exit.

    Iterating list_blobs follows all pages, excluding processed outputs.
    Date filtering uses the earliest retained accelerometer or GPS timestamp.
    Reading the content is necessary even with --date; upload time is unused.
    Sessions without supported sensors are skipped.
    """
    timezone = timezone or ZoneInfo("UTC")
    downloaded = skipped = 0
    for blob in client.list_blobs(bucket):
        if blob.name.startswith("processed/"):
            continue
        if not blob.name.lower().endswith(".json"):
            continue
        output_dir.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(
            dir=output_dir, prefix=".download-", suffix=".part", delete=False
        ) as handle:
            temporary_path = Path(handle.name)
        try:
            blob.download_to_filename(
                str(temporary_path), if_generation_match=blob.generation
            )
            session = select_sensors(json.loads(temporary_path.read_text(encoding="utf-8-sig")))
            if not session["payload"]:
                continue
            day = recording_day(session_start_ns(session), timezone)
            if selected_date is not None and day != selected_date:
                continue
            destination = destination_path(output_dir, day, blob.name)
            if destination.is_file() and not overwrite:
                skipped += 1
                continue
            destination.parent.mkdir(parents=True, exist_ok=True)
            temporary_path.write_text(
                json.dumps(session, ensure_ascii=False, separators=(",", ":")) + "\n",
                encoding="utf-8",
            )
            temporary_path.replace(destination)
        finally:
            temporary_path.unlink(missing_ok=True)
        downloaded += 1
        print(f"Downloaded {blob.name} -> {destination}")

    return downloaded, skipped


def main(argv: list[str] | None = None) -> int:
    load_dotenv(dotenv_path=DEFAULT_ENV_FILE, override=False)

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bucket", default=DEFAULT_BUCKET, help="Google Storage bucket name")
    parser.add_argument(
        "--credentials", type=Path,
        default=os.environ.get("SELF_COLLECTED_STORAGE_BUCKET_CRED"),
        help="Service-account JSON key file (or set SELF_COLLECTED_STORAGE_BUCKET_CRED)",
    )
    parser.add_argument("--date", type=parse_date, help="Only retain recordings from YYYY-MM-DD")
    parser.add_argument(
        "--timezone", type=parse_timezone, default="UTC",
        help="Timezone for date filtering and folders (default: UTC; e.g. Europe/Dublin)",
    )
    parser.add_argument(
        "--output-dir", type=Path, default=DEFAULT_OUTPUT,
        help="Destination directory (default: repository's data/collected/raw)",
    )
    parser.add_argument("--overwrite", action="store_true", help="Replace existing files")
    parser.add_argument(
        "--auth-clock-offset-seconds", type=int, default=0,
        help="Shift only the authentication clock (e.g. -600 for a clock 10 minutes fast)",
    )
    args = parser.parse_args(argv)
    if args.credentials is None:
        parser.error("Provide --credentials or set SELF_COLLECTED_STORAGE_BUCKET_CRED")
    credentials_path = args.credentials.expanduser()
    if not credentials_path.is_file():
        parser.error(f"Service-account key file does not exist: {credentials_path}")

    try:
        from google.cloud import storage
        with authentication_clock_offset(args.auth_clock_offset_seconds), \
                storage.Client.from_service_account_json(str(credentials_path)) as client:
            downloaded, skipped = download_data(
                client, bucket=args.bucket, output_dir=args.output_dir.expanduser(),
                selected_date=args.date, timezone=args.timezone, overwrite=args.overwrite,
            )
    except Exception as exc:
        print(f"Download failed: {exc}", file=sys.stderr)
        return 1
    print(f"Complete: {downloaded} downloaded, {skipped} existing files skipped.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
