"""Construct safe replay requests from a validated checkpoint."""
from urllib.parse import urlencode
from checkpoint import read


def request_path(checkpoint, secret, rate=1):
    value = read(checkpoint, secret)
    if rate not in (1, 4, 10):
        raise ValueError("rate must be 1, 4 or 10")
    return "/events?" + urlencode({"session": value["session"], "after": value["id"], "rate": rate})
