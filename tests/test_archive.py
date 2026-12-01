"""T186: archive a job — because it is no longer available or because the user will not apply to it — and restore it."""
from __future__ import annotations

H = {"x-jobhunt": "1"}


def _lead(client):
    return client.get("/api/leads").json()["leads"][0]


def _patch(client, deps, lead_id, body):
    return client.patch(f"/api/leads/{lead_id}", json=body, headers={**H, "origin": f"http://127.0.0.1:{deps.paths.port}"})


def test_archiving_stores_the_reason_the_note_and_the_day(client, deps):
    lead = _lead(client)
    r = _patch(client, deps, lead["id"], {"hidden": True, "archive_reason": "not_for_me", "archive_note": "  sales role  "})
    assert r.status_code == 200, r.text
    got = r.json()["lead"]
    assert got["hidden"] is True and got["archive_reason"] == "not_for_me" and got["archive_note"] == "sales role"
    assert got["archived_on"] == deps.today().isoformat()


def test_restoring_clears_the_reason(client, deps):
    lead = _lead(client)
    _patch(client, deps, lead["id"], {"hidden": True, "archive_reason": "gone"})
    got = _patch(client, deps, lead["id"], {"hidden": False}).json()["lead"]
    assert got["hidden"] is False and got["archive_reason"] is None and got["archive_note"] is None and got["archived_on"] is None


def test_a_reason_alone_does_not_archive(client, deps):
    assert _patch(client, deps, _lead(client)["id"], {"archive_reason": "gone"}).status_code == 422


def test_an_unknown_reason_is_refused(client, deps):
    assert _patch(client, deps, _lead(client)["id"], {"hidden": True, "archive_reason": "bored"}).status_code == 422



def test_the_page_scripts_are_checked_again_on_every_load(client):
    """T187: a browser that cached old modules showed no Archive button after the restart."""
    assert client.get("/js/drawer.js").headers.get("cache-control") == "no-cache"


def test_the_page_loads_its_scripts_under_an_address_of_this_build(client):
    """T187: a new address per build — the browser can not run the modules of an older one."""
    html = client.get("/").text
    import re
    src = re.search(r'src="(/v/[0-9a-f]{12}/js/app\.js)"', html).group(1)
    assert client.get(src).status_code == 200
    assert client.get(src.replace("app.js", "drawer.js")).text.count("data-hide") >= 1
