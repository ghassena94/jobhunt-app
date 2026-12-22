"""Independent review 2 — a job whose company and title have no letter or digit ("???" — "!!!") and
no link had no dedupe key at all: every import made a new lead of it and marked the last one gone,
so a restart lost its saved flag, its notes and its CVs to a lead that is no longer shown. S3, S2."""
from datetime import date

from jobhunt.leads.importer import add_manual_lead, import_all
from tests.legacy import import_every_list
from jobhunt.leads.markdown import lead_keys
from jobhunt.store import Store

TODAY = date(2026, 11, 28)


def test_every_job_has_a_dedupe_key():
    assert lead_keys("???", "!!!", []) == lead_keys(" ??? ", "!!!", [""])
    assert len(lead_keys("???", "!!!", [])) == 1
    assert lead_keys("???", "!!!", []) != lead_keys("???", "…", [])
    assert lead_keys("—", "Werkstudent (m/w/d)", []) != lead_keys("?", "Werkstudent (m/w/d)", [])
    # nothing changes for a job that has a key
    assert lead_keys("Acme", "Dev", ["https://acme.example/jobs/1"]) == {"ct:acme|dev", "url:acme.example/jobs/1"}


def test_importing_again_keeps_the_one_lead_and_its_state(cv_repo, tmp_path):
    store = Store(tmp_path / "jobhunt.db")
    import_every_list(cv_repo, store, TODAY)
    lead_id, created = add_manual_lead(cv_repo, store, company="???", title="!!!", category="technical", today=TODAY)
    assert created is True
    store.set_lead_flags(lead_id, saved=True, notes="ask Kim")
    before = len(store.list_leads(include_gone=True))
    for _ in range(3):
        import_every_list(cv_repo, store, TODAY)
    mine = [l for l in store.list_leads(include_gone=True) if l["company"] == "???"]
    assert [(l["id"], l["saved"], l["gone"], l["notes"]) for l in mine] == [(lead_id, True, False, "ask Kim")]
    assert len(store.list_leads(include_gone=True)) == before


def test_adding_the_same_job_twice_by_hand_is_one_job(client):
    body = {"company": "???", "title": "!!!", "category": "technical"}
    first = client.post("/api/leads", json=body)
    second = client.post("/api/leads", json=body)
    assert (first.status_code, second.status_code) == (201, 200)
    assert first.json()["lead"]["id"] == second.json()["lead"]["id"]
