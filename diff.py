"""Compare two validated recordings and locate the first divergence."""
from hashlib import sha256


def compare(left, right):
    """Return stable identity and row-level differences for replay debugging."""
    common = min(len(left.rows), len(right.rows))
    first = next((i for i in range(common) if left.rows[i] != right.rows[i]), None)
    return {"left_session": left.meta["session"], "right_session": right.meta["session"],
            "same": first is None and len(left.rows) == len(right.rows),
            "first_difference": first, "left_count": len(left.rows), "right_count": len(right.rows),
            "left_sha256": sha256(left.data).hexdigest(), "right_sha256": sha256(right.data).hexdigest()}
