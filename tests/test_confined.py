"""A CV file that is there but can not be read is the user's `profile_error`, not `internal` (S2)."""
import pytest

from tests.test_api_cv import start
from tests.test_api_leads import lead_of


# ---- the bank -----------------------------------------------------------------------------------------

def test_a_bank_that_is_there_but_can_not_be_read_fails_the_run_as_profile_error(client, cv_repo):
    bank = cv_repo / "master_cv.tex"
    bank.unlink()
    bank.mkdir()                                                   # exists, and reading it is an OSError
    run = client.get(f"/api/cv-runs/{start(client, lead_of(client, 'Northwind AG')['id'])}").json()
    assert (run["status"], run["error"]["code"]) == ("failed", "profile_error")
    assert "master_cv.tex" in run["error"]["message"]


def test_a_bank_that_is_not_utf8_is_a_profile_error_for_the_analysis_too(client, cv_repo):
    (cv_repo / "master_cv.tex").write_bytes(b"\\documentclass{resume}\n\xff\xfe broken \xe4\n")
    lead = lead_of(client, "Northwind AG")
    client.put(f"/api/leads/{lead['id']}/posting", json={"text": "Werkstudent Python, 20 h/Woche"})
    r = client.post(f"/api/leads/{lead['id']}/analysis")
    assert r.status_code == 409 and r.json()["error"]["code"] == "profile_error"


def test_a_bank_without_read_permission_is_a_profile_error(client, cv_repo):
    import os
    bank = cv_repo / "master_cv.tex"
    bank.chmod(0)
    if os.access(bank, os.R_OK):                                   # running as root: permissions do not bind
        pytest.skip("cannot make a file unreadable here")
    try:
        run = client.get(f"/api/cv-runs/{start(client, lead_of(client, 'Northwind AG')['id'])}").json()
    finally:
        bank.chmod(0o644)
    assert (run["status"], run["error"]["code"]) == ("failed", "profile_error")
    assert "can not be read" in run["error"]["message"]
