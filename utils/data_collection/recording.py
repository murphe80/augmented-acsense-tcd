"""Shared sensor selection and timestamp handling for collected recordings."""

from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
import json


SUPPORTED_SENSORS = frozenset({"accelerometer", "location"})  # location is GPS.


def session_key(entry: dict) -> str:
    """Identify a session consistently in post-processing and the dashboard."""
    metadata = entry.get("session_metadata", {})
    session_id = metadata.get("sessionId")
    return json.dumps([metadata.get("deviceId"), session_id,
                       entry.get("source_file") if session_id is None else None])


def select_sensors(session: dict) -> dict:
    """Keep only accelerometer and GPS samples, preserving session metadata."""
    if not isinstance(session, dict) or not isinstance(session.get("payload"), list):
        raise ValueError("Expected a JSON session with a payload array")
    payload = []
    for record in session["payload"]:
        if not isinstance(record, dict) or not isinstance(record.get("name"), str):
            raise ValueError("Expected a sensor record with a string name")
        if record["name"] in SUPPORTED_SENSORS:
            payload.append(record)
    return {**session, "payload": payload}


def epoch_ns(value) -> int:
    """Read ISO-8601 or contemporary Unix seconds/milliseconds/microseconds/ns.

    Decimal arithmetic keeps nanosecond timestamps out of floating point.
    Relative device clocks are deliberately rejected.
    """
    if isinstance(value, bool) or value is None:
        raise ValueError(f"Invalid recording timestamp: {value!r}")
    try:
        number = Decimal(str(value))
    except InvalidOperation:
        parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        if parsed.tzinfo is None:
            raise ValueError(f"Recording timestamp needs a timezone: {value!r}")
        delta = parsed.astimezone(timezone.utc) - datetime(1970, 1, 1, tzinfo=timezone.utc)
        return ((delta.days * 86400 + delta.seconds) * 1_000_000 + delta.microseconds) * 1000
    if not number.is_finite() or number < 946684800:
        raise ValueError(f"Expected a Unix recording timestamp, got {value!r}")
    for threshold, multiplier in ((10**11, 10**9), (10**14, 10**6), (10**17, 1000), (10**20, 1)):
        if number < threshold:
            return int(number * multiplier)
    raise ValueError(f"Recording timestamp is out of range: {value!r}")


def session_start_ns(session: dict) -> int:
    """Group a session by its earliest retained sample."""
    if not isinstance(session, dict) or not isinstance(session.get("payload"), list):
        raise ValueError("Expected a JSON session with a payload array")
    times = [epoch_ns(record["time"]) for record in session["payload"]
             if isinstance(record, dict) and "time" in record]
    if not times:
        raise ValueError("Session has no recording timestamps; cannot assign a recording date")
    return min(times)


def recording_day(timestamp_ns: int, zone):
    return datetime.fromtimestamp(timestamp_ns // 1_000_000_000, timezone.utc).astimezone(zone).date()
