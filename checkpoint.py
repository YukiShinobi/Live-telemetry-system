"""Opaque, tamper-evident reconnect checkpoints."""
import base64
import hashlib
import hmac
import json


def issue(session, event_id, secret):
    if not session or event_id < 0 or not secret:
        raise ValueError("session, non-negative event id and secret are required")
    body = json.dumps({"session": session, "id": event_id}, separators=(",", ":")).encode()
    mac = hmac.new(secret.encode(), body, hashlib.sha256).digest()[:16]
    return base64.urlsafe_b64encode(body + b"." + mac).decode().rstrip("=")


def read(token, secret):
    try:
        raw = base64.urlsafe_b64decode(token + "=" * (-len(token) % 4))
        body, mac = raw.rsplit(b".", 1)
        expected = hmac.new(secret.encode(), body, hashlib.sha256).digest()[:16]
        if not hmac.compare_digest(mac, expected):
            raise ValueError("checkpoint signature mismatch")
        value = json.loads(body)
    except (ValueError, json.JSONDecodeError, KeyError) as exc:
        raise ValueError("invalid checkpoint") from exc
    if not isinstance(value.get("session"), str) or not isinstance(value.get("id"), int):
        raise ValueError("invalid checkpoint payload")
    return value
