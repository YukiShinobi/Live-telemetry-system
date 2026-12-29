"""SSE replay protocol helpers for clients that reconnect outside a browser."""
import json


def parse_event(frame):
    """Parse one replay frame and return its integer id and JSON payload."""
    lines = frame.decode("utf8").splitlines()
    event_id = next((line[4:] for line in lines if line.startswith("id: ")), None)
    data = next((line[6:] for line in lines if line.startswith("data: ")), None)
    if event_id is None or data is None:
        raise ValueError("replay frame needs id and data")
    try:
        event_id = int(event_id)
        payload = json.loads(data)
    except (ValueError, json.JSONDecodeError) as exc:
        raise ValueError("invalid replay frame") from exc
    if event_id < 1 or not isinstance(payload, dict):
        raise ValueError("invalid replay event")
    return event_id, payload


def validate_sequence(frames, after=0):
    """Check that frames are contiguous and return the final Last-Event-ID."""
    expected = after + 1
    last = after
    for frame in frames:
        event_id, _ = parse_event(frame)
        if event_id != expected:
            raise ValueError(f"replay id gap: expected {expected}, got {event_id}")
        last = event_id
        expected += 1
    return last
