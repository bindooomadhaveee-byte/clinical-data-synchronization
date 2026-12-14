"""Conflict-resolution rule shared by server and clients.

Strategy: last-write-wins. Each record carries `updated_at` (ISO-8601 UTC)
and `origin` (id of the clinic that made the edit). Ties on timestamp are
broken by `origin` so every node deterministically picks the same winner.
"""
from datetime import datetime, timezone

FIELDS = ["id", "patient_name", "dob", "diagnosis", "notes",
          "updated_at", "origin", "deleted"]


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="microseconds")


def version_key(rec: dict) -> tuple:
    return (rec["updated_at"], rec["origin"])


def incoming_wins(incoming: dict, existing: dict | None) -> bool:
    """True if `incoming` should replace `existing`."""
    if existing is None:
        return True
    return version_key(incoming) > version_key(existing)
