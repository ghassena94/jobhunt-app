"""S2 — leads over HTTP: listing, read-time freshness and scopes, persistent flags, meta."""
from datetime import datetime, timezone

from tests.conftest import make_client


def lead_of(client, company: str) -> dict:
    return next(l for l in client.get("/api/leads").json()["leads"] if l["company"] == company)


def test_leads_are_imported_at_startup_and_listed(client):
    r = client.get("/api/leads")
    assert r.status_code == 200
    assert len(r.json()["leads"]) == 16              # 15 from the lists + 1 only in the tracker


def test_listed_lead_has_flags_freshness_scopes_and_application_state(client):
    lead = lead_of(client, "Northwind AG")
    assert lead["freshness"] == "this week"
    assert lead["scopes"] == ["berlin", "remote", "alerts"]
    assert lead["saved"] is False and lead["hidden"] is False
    assert lead["application_status"] is None
    assert lead["has_cv"] is False
    assert lead["url"].startswith("https://de.linkedin.com/jobs/view/")


def test_freshness_buckets_at_the_fixture_clock(client):
    assert lead_of(client, "Contoso Energy")["freshness"] == "1–2 weeks"     # ≈2026-11-20, 8 days
    assert lead_of(client, "Adatum SE")["freshness"] == "this week"          # 2026-11-05, posted again 2026-11-22 (T42)
    assert lead_of(client, "Tailspin Toys")["freshness"] == "older"          # 2026-10-10
    assert lead_of(client, "Fabrikam")["freshness"] == "unknown"             # —


def test_freshness_changes_when_the_clock_moves(client, clock):
    assert lead_of(client, "Northwind AG")["freshness"] == "this week"
    clock.now = datetime(2026, 12, 8, 12, 0, tzinfo=timezone.utc)            # 11 days after 2026-11-27
    assert lead_of(client, "Northwind AG")["freshness"] == "1–2 weeks"


def test_scopes_of_berlin_remote_and_alert_leads(client):
    assert lead_of(client, "Fabrikam")["scopes"] == ["berlin"]
    assert lead_of(client, "Proseware")["scopes"] == ["remote"]
    assert lead_of(client, "Blue Yonder Labs")["scopes"] == ["berlin", "alerts"]
    assert lead_of(client, "Fourth Coffee")["scopes"] == ["remote", "alerts"]


def test_patch_sets_saved_hidden_notes_and_category(client):
    lead_id = lead_of(client, "Fabrikam")["id"]
    r = client.patch(f"/api/leads/{lead_id}", json={"saved": True, "notes": "call Sam", "category": "hybrid"})
    assert r.status_code == 200
    assert r.json()["lead"]["saved"] is True
    lead = lead_of(client, "Fabrikam")
    assert (lead["saved"], lead["hidden"], lead["notes"], lead["category"]) == (True, False, "call Sam", "hybrid")


def test_flags_survive_app_recreation_and_reimport_on_the_same_data_dir(client, deps):
    lead_id = lead_of(client, "Fabrikam")["id"]
    client.patch(f"/api/leads/{lead_id}", json={"saved": True, "hidden": True, "notes": "n1"})
    from jobhunt.app import Deps
    second = make_client(Deps.for_paths(deps.paths, clock=deps.clock, provider_override="fake"))
    lead = lead_of(second, "Fabrikam")
    assert lead["id"] == lead_id
    assert (lead["saved"], lead["hidden"], lead["notes"]) == (True, True, "n1")
    assert len(second.get("/api/leads").json()["leads"]) == 16


def test_patch_rejects_an_unknown_category_and_unknown_fields(client):
    lead_id = lead_of(client, "Fabrikam")["id"]
    assert client.patch(f"/api/leads/{lead_id}", json={"category": "sales"}).status_code == 422
    r = client.patch(f"/api/leads/{lead_id}", json={"company": "Evil"})
    assert r.status_code == 422
    assert r.json()["error"]["code"] == "invalid_request"


def test_unknown_lead_is_a_404_envelope(client):
    for r in (client.get("/api/leads/99999"), client.patch("/api/leads/99999", json={"saved": True})):
        assert r.status_code == 404
        assert r.json() == {"error": {"code": "not_found", "message": "Lead not found"}}


def test_lead_detail_has_the_lead_and_empty_related_collections(client):
    lead_id = lead_of(client, "Müller & Söhne GmbH")["id"]
    body = client.get(f"/api/leads/{lead_id}").json()
    assert body["lead"]["title"] == "Werkstudent (m/w/d) KI/Agenten"
    assert body["lead"]["freshness"] == "this week"
    assert body["posting"] is None and body["application"] is None
    assert body["events"] == [] and body["versions"] == []


def test_hostile_title_is_returned_as_plain_data(client):
    lead = lead_of(client, "Tailspin Toys")
    assert lead["title"] == "<img src=x onerror=alert(1)>"


def test_meta_reports_counts_and_the_last_import(client):
    lead_id = lead_of(client, "Fabrikam")["id"]
    client.patch(f"/api/leads/{lead_id}", json={"saved": True})
    meta = client.get("/api/meta").json()
    assert meta["counts"] == {"all": 16, "berlin": 10, "remote": 7, "alerts": 6, "saved": 1, "applied": 2}
    assert meta["last_import"]["at"] == "2026-11-28T12:00:00+00:00"
    assert meta["last_import"]["stats"]["new"] == 0           # T202: all 15 were in the store; the start read app + alerts only
    assert set(meta["last_import"]["stats"]["lists"]) == {"alerts"}
    assert meta["cv_repo"]["ok"] is True


def test_missing_cv_repo_does_not_stop_the_app(deps, tmp_path):
    import dataclasses
    from jobhunt.app import Deps
    paths = dataclasses.replace(deps.paths, cv_repo=tmp_path / "nowhere", data_dir=tmp_path / "data2")
    c = make_client(Deps.for_paths(paths, clock=deps.clock))
    assert c.get("/api/leads").json() == {"leads": []}
    assert c.get("/api/meta").json()["cv_repo"]["ok"] is False
