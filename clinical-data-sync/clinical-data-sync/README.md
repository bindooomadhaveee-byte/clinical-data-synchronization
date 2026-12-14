# Clinical Data Synchronization

A simple base project showing how multiple clinics keep patient records in sync
with a central server, even when clinics work offline.

## Architecture
- **server/** – Flask + SQLite central store. `POST /api/push`, `GET /api/pull?since=N`.
- **client/** – `ClinicNode`: local SQLite DB, offline CRUD, `sync()` (push dirty → pull new).
- **common/merge.py** – conflict rule: last-write-wins by `updated_at`, ties broken by clinic id.
- Soft deletes so deletions propagate. Server assigns a monotonically increasing `seq`
  so pulls don't depend on clocks.

## Run
```bash
python -m venv venv && source venv/bin/activate   # Windows: venv\Scripts\activate
pip install -r requirements.txt
python -m server.app                               # terminal 1 (port 5000)

python -m client.cli --clinic clinicA add "Asha Rao" --dob 1990-04-12 --diagnosis Asthma
python -m client.cli --clinic clinicA sync
python -m client.cli --clinic clinicB sync
python -m client.cli --clinic clinicB list
```

## Tests
```bash
pytest -q
```

## Ideas to extend
Authentication (API keys/JWT), TLS, field-level merge, audit trail, FHIR resource
format, encryption at rest, background sync scheduler. Real patient data requires
HIPAA/GDPR-grade security — this is a learning base, not production code.
