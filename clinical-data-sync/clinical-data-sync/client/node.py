"""Offline-first clinic node with a local SQLite DB and sync to the server."""
import sqlite3
import uuid

import requests

from common.merge import FIELDS, incoming_wins, now_iso

SCHEMA = """
CREATE TABLE IF NOT EXISTS records (
    id TEXT PRIMARY KEY,
    patient_name TEXT NOT NULL,
    dob TEXT, diagnosis TEXT, notes TEXT,
    updated_at TEXT NOT NULL,
    origin TEXT NOT NULL,
    deleted INTEGER NOT NULL DEFAULT 0,
    dirty INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS sync_state (k TEXT PRIMARY KEY, v TEXT);
"""


class ClinicNode:
    def __init__(self, clinic_id: str, db_path: str = ":memory:",
                 server_url: str = "http://localhost:5000", http=None):
        self.clinic_id = clinic_id
        self.server_url = server_url.rstrip("/")
        self.http = http or requests  # anything with .get/.post returning .json()
        self.db = sqlite3.connect(db_path)
        self.db.row_factory = sqlite3.Row
        self.db.executescript(SCHEMA)

    # ---------- local CRUD ----------
    def add_record(self, patient_name, dob="", diagnosis="", notes="") -> str:
        rid = str(uuid.uuid4())
        self.db.execute(
            "INSERT INTO records VALUES(?,?,?,?,?,?,?,0,1)",
            (rid, patient_name, dob, diagnosis, notes, now_iso(), self.clinic_id))
        self.db.commit()
        return rid

    def update_record(self, rid, **changes):
        allowed = {"patient_name", "dob", "diagnosis", "notes"}
        if not changes or set(changes) - allowed:
            raise ValueError(f"updatable fields: {sorted(allowed)}")
        sets = ", ".join(f"{k}=?" for k in changes)
        cur = self.db.execute(
            f"UPDATE records SET {sets}, updated_at=?, origin=?, dirty=1 WHERE id=?",
            (*changes.values(), now_iso(), self.clinic_id, rid))
        if cur.rowcount == 0:
            raise KeyError(rid)
        self.db.commit()

    def delete_record(self, rid):
        """Soft delete so the deletion can sync too."""
        cur = self.db.execute(
            "UPDATE records SET deleted=1, updated_at=?, origin=?, dirty=1 WHERE id=?",
            (now_iso(), self.clinic_id, rid))
        if cur.rowcount == 0:
            raise KeyError(rid)
        self.db.commit()

    def list_records(self, include_deleted=False):
        q = "SELECT * FROM records" + ("" if include_deleted else " WHERE deleted=0")
        return [dict(r) for r in self.db.execute(q + " ORDER BY patient_name")]

    # ---------- sync ----------
    def _get_state(self, key, default="0"):
        r = self.db.execute("SELECT v FROM sync_state WHERE k=?", (key,)).fetchone()
        return r["v"] if r else default

    def _set_state(self, key, val):
        self.db.execute("INSERT OR REPLACE INTO sync_state VALUES(?,?)", (key, str(val)))

    def sync(self) -> dict:
        pushed = self._push()
        pulled = self._pull()
        return {**pushed, **pulled}

    def _push(self):
        rows = self.db.execute("SELECT * FROM records WHERE dirty=1").fetchall()
        if not rows:
            return {"pushed": 0, "rejected": 0}
        payload = []
        for r in rows:
            rec = {k: r[k] for k in FIELDS}
            rec["deleted"] = bool(rec["deleted"])
            payload.append(rec)
        resp = self.http.post(f"{self.server_url}/api/push",
                              json={"clinic": self.clinic_id, "records": payload})
        resp.raise_for_status()
        data = resp.json()
        # Server has seen everything we sent; losers get corrected on pull.
        self.db.executemany("UPDATE records SET dirty=0 WHERE id=?",
                            [(r["id"],) for r in rows])
        self.db.commit()
        return {"pushed": len(data["applied"]), "rejected": len(data["conflicts"])}

    def _pull(self):
        since = int(self._get_state("last_seq"))
        resp = self.http.get(f"{self.server_url}/api/pull", params={"since": since})
        resp.raise_for_status()
        data = resp.json()
        applied = 0
        for rec in data["records"]:
            row = self.db.execute("SELECT * FROM records WHERE id=?", (rec["id"],)).fetchone()
            if row and row["dirty"] and not incoming_wins(rec, dict(row)):
                continue  # local unsynced edit is newer; keep it, push next time
            self.db.execute(
                """INSERT OR REPLACE INTO records
                   (id,patient_name,dob,diagnosis,notes,updated_at,origin,deleted,dirty)
                   VALUES(?,?,?,?,?,?,?,?,0)""",
                (rec["id"], rec["patient_name"], rec["dob"], rec["diagnosis"],
                 rec["notes"], rec["updated_at"], rec["origin"], int(rec["deleted"])))
            applied += 1
        self._set_state("last_seq", data["last_seq"])
        self.db.commit()
        return {"pulled": applied}
