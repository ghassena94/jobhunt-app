"""The cover letter has versions like the CV (issue #110): every letter the AI writes and every saved edit is one, nothing
is overwritten, and one of them may be chosen for the application."""
import pytest

from jobhunt.cv.ats import extract_text
from tests.helpers import northwind, write_letter


@pytest.fixture
def lead_id(client) -> int:
    return northwind(client)


def call(client, method, lead_id, path="", **kwargs):
    r = client.request(method, f"/api/leads/{lead_id}/cover-letter{path}", **kwargs)
    assert r.status_code == 200, r.text
    return r.json()


def detail(client, lead_id) -> dict:
    return client.get(f"/api/leads/{lead_id}").json()


def test_a_new_letter_and_an_edit_are_versions_and_nothing_is_overwritten(client, lead_id):
    v1 = write_letter(client, lead_id, comment="mention January")
    v2 = write_letter(client, lead_id, "de")
    edited = v1["text"].replace("Dear", "Hello")
    made = call(client, "PUT", lead_id, f"?version_id={v1['id']}", json={"text": edited})        # an edit of v1, not of the newest
    v3 = made["cover_letter"]
    assert (v1["n"], v2["n"], v3["n"], v3["from_n"], v3["edited"], v3["language"]) == (1, 2, 3, 1, True, "en")
    assert [(l["n"], l["edited"], l["from_n"]) for l in made["letters"]] == [(1, False, None), (2, False, None), (3, True, 1)]
    assert made["letters"][0]["comment"] == "mention January" and "text" not in made["letters"][0]
    for v in (v1, v2, v3):
        assert call(client, "GET", lead_id, f"?version_id={v['id']}")["cover_letter"]["text"] == v["text"]
    again = call(client, "PUT", lead_id, f"?version_id={v3['id']}", json={"text": edited + "\n"})
    assert again["cover_letter"]["id"] == v3["id"] and len(again["letters"]) == 3                 # the same text is no version


def test_the_newest_is_in_use_until_one_is_chosen(client, lead_id):
    v1, v2 = write_letter(client, lead_id), write_letter(client, lead_id, "de")
    assert detail(client, lead_id)["docs"]["cover_letter"]["id"] == v2["id"]
    chosen = call(client, "POST", lead_id, f"/choose?version_id={v1['id']}")
    assert [l["chosen"] for l in chosen["letters"]] == [True, False]
    v3 = call(client, "PUT", lead_id, f"?version_id={v1['id']}", json={"text": "Dear team,\n\nHello.\n\nAlex"})["cover_letter"]
    assert v3["chosen"] is False                                                                 # an edit of the chosen one is not chosen by itself
    now = detail(client, lead_id)
    assert now["docs"]["cover_letter"]["id"] == v1["id"] and [l["chosen"] for l in now["letters"]] == [True, False, False]
    assert next(s for s in now["checklist"]["steps"] if s["key"] == "cover_letter")["detail"] == "v1"
    assert "Dear" in extract_text(client.get(f"/api/leads/{lead_id}/cover-letter/pdf").content)   # without an id: the one in use
    assert [l["chosen"] for l in call(client, "POST", lead_id, f"/choose?version_id={v3['id']}")["letters"]] == [False, False, True]


def test_recipient_and_pdf_belong_to_their_version(client, paths, lead_id):
    v1, v2 = write_letter(client, lead_id), write_letter(client, lead_id, "de")
    call(client, "PUT", lead_id, f"/recipient?version_id={v1['id']}", json={"text": "Northwind AG\nMs Weber"})
    one = call(client, "POST", lead_id, f"/pdf?version_id={v1['id']}")["cover_letter"]["pdf"]
    two = call(client, "POST", lead_id, f"/pdf?version_id={v2['id']}")["cover_letter"]["pdf"]
    assert one["recipient"] == ["Northwind AG", "Ms Weber"] and "Ms Weber" not in two["recipient"] and one["filename"] != two["filename"]
    assert (paths.data_dir / "letters" / str(lead_id) / str(v1["id"]) / f"{one['digest']}.pdf").is_file()      # v2's PDF did not take it away
    text = extract_text(client.get(f"/api/leads/{lead_id}/cover-letter/pdf?version_id={v1['id']}").content)
    assert "Ms Weber" in text
    v3 = call(client, "PUT", lead_id, f"?version_id={v1['id']}", json={"text": v1["text"] + "\nPS"})["cover_letter"]
    assert v3["recipient"] == "Northwind AG\nMs Weber" and v3["pdf"] is None


def test_a_version_of_another_job_or_none_is_not_found(client, lead_id):
    v1 = write_letter(client, lead_id)
    other = next(l["id"] for l in client.get("/api/leads").json()["leads"] if l["id"] != lead_id)
    base = f"/api/leads/{other}/cover-letter"
    for r in (client.get(f"{base}?version_id={v1['id']}"), client.post(f"{base}/choose?version_id={v1['id']}"),
              client.put(f"{base}?version_id={v1['id']}", json={"text": "x"}), client.get(f"{base}/pdf?version_id={v1['id']}")):
        assert r.status_code == 404
    assert detail(client, other)["letters"] == []
