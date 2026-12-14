import pytest
from client.node import ClinicNode
from server.app import create_app


class FlaskAdapter:
    """Lets ClinicNode talk to the Flask test client like `requests`."""
    def __init__(self, tc): self.tc = tc
    class _R:
        def __init__(s, r): s.r = r
        def json(s): return s.r.get_json()
        def raise_for_status(s): assert s.r.status_code < 400, s.r.data
    def post(self, url, json=None):
        return self._R(self.tc.post(url.split("//localhost:5000")[-1], json=json))
    def get(self, url, params=None):
        return self._R(self.tc.get(url.split("//localhost:5000")[-1], query_string=params))


@pytest.fixture
def setup(tmp_path):
    app = create_app(str(tmp_path / "s.db"))
    http = FlaskAdapter(app.test_client())
    return ClinicNode("A", http=http), ClinicNode("B", http=http)


def test_record_propagates(setup):
    a, b = setup
    a.add_record("Asha Rao", "1990-04-12", "Asthma")
    a.sync(); b.sync()
    assert [r["patient_name"] for r in b.list_records()] == ["Asha Rao"]


def test_last_write_wins(setup):
    a, b = setup
    rid = a.add_record("Ravi", diagnosis="Flu")
    a.sync(); b.sync()
    a.update_record(rid, diagnosis="Cold"); b.update_record(rid, diagnosis="Dengue")  # B is later
    a.sync(); b.sync(); a.sync()
    assert a.list_records()[0]["diagnosis"] == b.list_records()[0]["diagnosis"] == "Dengue"


def test_delete_syncs(setup):
    a, b = setup
    rid = a.add_record("Temp")
    a.sync(); b.sync(); b.delete_record(rid); b.sync(); a.sync()
    assert a.list_records() == []


def test_offline_edits_survive_pull(setup):
    a, b = setup
    rid = a.add_record("Meena", diagnosis="x")
    a.sync(); b.sync()
    a.update_record(rid, diagnosis="old"); a.sync()
    b.update_record(rid, diagnosis="newer-local")   # newer than A's edit
    b.sync(); a.sync()
    assert a.list_records()[0]["diagnosis"] == "newer-local"
