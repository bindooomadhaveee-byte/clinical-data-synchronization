"""Central sync server. Run: python -m server.app"""
import os
import sqlite3
from flask import Flask, jsonify, request, g

from common.merge import FIELDS, incoming_wins

SCHEMA = """
CREATE TABLE IF NOT EXISTS records (
    id TEXT PRIMARY KEY,
    patient_name TEXT NOT NULL,
    dob TEXT,
    diagnosis TEXT,
    notes TEXT,
    updated_at TEXT NOT NULL,
    origin TEXT NOT NULL,
    deleted INTEGER NOT NULL DEFAULT 0,
    seq INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_records_seq ON records(seq);
CREATE TABLE IF NOT EXISTS sync_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ts TEXT DEFAULT CURRENT_TIMESTAMP,
    clinic TEXT, record_id TEXT, outcome TEXT
);
"""


def create_app(db_path: str | None = None) -> Flask:
    app = Flask(__name__)
    app.config["DB_PATH"] = db_path or os.environ.get("SERVER_DB", "server.db")

    def get_db():
        if "db" not in g:
            g.db = sqlite3.connect(app.config["DB_PATH"])
            g.db.row_factory = sqlite3.Row
        return g.db

    @app.teardown_appcontext
    def close_db(_):
        db = g.pop("db", None)
        if db:
            db.close()

    with sqlite3.connect(app.config["DB_PATH"]) as c:
        c.executescript(SCHEMA)

    @app.get("/api/health")
    def health():
        return {"status": "ok"}

    @app.post("/api/push")
    def push():
        body = request.get_json(force=True)
        clinic = body.get("clinic", "unknown")
        applied, conflicts = [], []
        db = get_db()
        for rec in body.get("records", []):
            if any(f not in rec for f in FIELDS):
                return jsonify(error=f"record missing fields: {rec.get('id')}"), 400
            row = db.execute("SELECT * FROM records WHERE id=?", (rec["id"],)).fetchone()
            if incoming_wins(rec, dict(row) if row else None):
                seq = db.execute("SELECT COALESCE(MAX(seq),0)+1 FROM records").fetchone()[0]
                db.execute(
                    """INSERT INTO records(id,patient_name,dob,diagnosis,notes,
                           updated_at,origin,deleted,seq)
                       VALUES(?,?,?,?,?,?,?,?,?)
                       ON CONFLICT(id) DO UPDATE SET
                         patient_name=excluded.patient_name, dob=excluded.dob,
                         diagnosis=excluded.diagnosis, notes=excluded.notes,
                         updated_at=excluded.updated_at, origin=excluded.origin,
                         deleted=excluded.deleted, seq=excluded.seq""",
                    (rec["id"], rec["patient_name"], rec["dob"], rec["diagnosis"],
                     rec["notes"], rec["updated_at"], rec["origin"],
                     int(rec["deleted"]), seq))
                applied.append(rec["id"])
                db.execute("INSERT INTO sync_log(clinic,record_id,outcome) VALUES(?,?,?)",
                           (clinic, rec["id"], "applied"))
            else:
                conflicts.append(rec["id"])
                db.execute("INSERT INTO sync_log(clinic,record_id,outcome) VALUES(?,?,?)",
                           (clinic, rec["id"], "rejected_older"))
        db.commit()
        return jsonify(applied=applied, conflicts=conflicts)

    @app.get("/api/pull")
    def pull():
        since = int(request.args.get("since", 0))
        rows = get_db().execute(
            "SELECT * FROM records WHERE seq > ? ORDER BY seq", (since,)).fetchall()
        records = [{k: r[k] for k in FIELDS} for r in rows]
        for rec, r in zip(records, rows):
            rec["deleted"] = bool(rec["deleted"])
        last = rows[-1]["seq"] if rows else since
        return jsonify(records=records, last_seq=last)

    return app


if __name__ == "__main__":
    create_app().run(host="0.0.0.0", port=int(os.environ.get("PORT", 5000)))
