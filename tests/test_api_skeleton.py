"""The HTTP shell: health, security middleware, error envelope."""
import dataclasses
import re
from pathlib import Path

import pytest

from jobhunt.config import Paths
from tests.conftest import make_client


def test_health_reports_ok(client):
    r = client.get("/api/health")
    assert r.status_code == 200
    assert r.json()["ok"] is True
    assert r.json()["version"] == "0.1.0"


def test_index_serves_the_shell(client):
    r = client.get("/")
    assert r.status_code == 200
    assert 'class="side"' in r.text
    assert "jobhunt" in r.text
    css = client.get("/app.css")
    assert css.status_code == 200
    assert "--bg:light-dark(#f6f6f2,#191919)" in css.text


def test_the_day_or_night_mode_is_set_before_anything_is_drawn(client):
    page = client.get("/").text
    script = re.search(r'<script src="(/v/\w+/js/theme\.js)"></script>', page)      # not a module or deferred: it would run too late
    assert script and script.start() < page.index("<body>")
    assert client.get(script[1]).status_code == 200
    assert 'id="theme" role="switch"' in page


def test_post_without_csrf_header_is_rejected(client):
    r = client.post("/api/health", headers={"X-JobHunt": ""})
    assert r.status_code == 403
    assert r.json()["error"]["code"] == "csrf"


def test_post_from_a_foreign_origin_is_rejected(client):
    r = client.post("/api/health", headers={"Origin": "https://evil.example"})
    assert r.status_code == 403
    assert r.json()["error"]["code"] == "csrf"


def test_post_from_own_origin_passes_the_csrf_check(client):
    r = client.post("/api/health", headers={"Origin": "http://127.0.0.1:8765"})
    assert r.status_code == 405  # reached routing: health is GET-only


def test_foreign_host_header_is_rejected(client):
    r = client.get("/api/health", headers={"Host": "evil.example"})
    assert r.status_code == 400
    assert r.json()["error"]["code"] == "bad_host"


def test_localhost_host_header_is_accepted(client):
    assert client.get("/api/health", headers={"Host": "localhost:8765"}).status_code == 200


def test_every_response_carries_the_csp_header(client):
    expected = ("default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; "
                "object-src 'none'; base-uri 'none'; frame-ancestors 'self'; form-action 'self'")
    for r in (
        client.get("/api/health"),
        client.get("/"),
        client.get("/api/nope"),
        client.get("/api/health", headers={"Host": "evil.example"}),
        client.post("/api/health", headers={"X-JobHunt": ""}),
    ):
        assert r.headers["content-security-policy"] == expected


def test_unknown_api_path_returns_the_error_envelope(client):
    r = client.get("/api/nope")
    assert r.status_code == 404
    assert r.json() == {"error": {"code": "not_found", "message": "Not found"}}


def test_paths_come_from_the_environment(tmp_path):
    p = Paths.from_env({"JOBHUNT_PORT": "9001", "JOBHUNT_DATA_DIR": str(tmp_path / "d"),
                        "JOBHUNT_CV_REPO": str(tmp_path / "repo"), "JOBHUNT_HOME": str(tmp_path / "h"),
                        "JOBHUNT_PROVIDER": "fake"}, app_root=tmp_path / "app")
    assert p.port == 9001
    assert p.data_dir == tmp_path / "d"
    assert p.cv_repo == tmp_path / "repo"
    assert p.home == tmp_path / "h"
    assert p.provider_override == "fake"


def test_by_default_everything_is_in_the_data_folder_of_the_app(tmp_path):
    """One folder for everything the app keeps — the database, the CV repo, the settings and secrets — and nothing
    in the user's home folder or beside the app."""
    p = Paths.from_env({"HOME": str(tmp_path)}, app_root=tmp_path / "x" / "jobhunt-app")
    data = tmp_path / "x" / "jobhunt-app" / "data"
    assert p.port == 8765
    assert p.data_dir == data
    assert p.cv_repo == data / "cv_repo"
    assert p.home == data / "settings"
    assert not hasattr(p, "reports_dir") and not hasattr(p, "keychain")
    assert p.tectonic_bin == "tectonic"
    assert p.claude_bin == "claude"
    assert p.codex_bin == "codex"
    assert Paths.from_env({"HOME": str(tmp_path), "JOBHUNT_CODEX_BIN": "/opt/codex"}, app_root=tmp_path).codex_bin == "/opt/codex"


def test_shell_and_scripts_load_nothing_from_other_hosts(client):
    pages = ["/", "/app.css", "/js/app.js", "/js/api.js", "/js/state.js", "/js/card.js", "/js/util.js",
             "/js/drawer.js", "/js/views/home.js", "/js/views/jobs.js"]
    for page in pages:
        r = client.get(page)
        assert r.status_code == 200, page
        assert "https://" not in r.text and "http://" not in r.text.replace("http://www.w3.org", ""), page
    assert "javascript" in client.get("/js/app.js").headers["content-type"]


# ---- a preview name for trying a PR (scripts/dev/try-pr.sh): JOBHUNT_PUBLIC_HOST ---------------------------

def _preview_client(deps, public_host):
    return make_client(dataclasses.replace(deps, paths=dataclasses.replace(deps.paths, public_host=public_host)))


def test_the_preview_name_is_accepted_only_when_it_is_set(deps):
    preview = _preview_client(deps, "pr54.localhost")
    assert preview.get("/api/health", headers={"Host": "pr54.localhost"}).status_code == 200
    assert preview.post("/api/health", headers={"Host": "pr54.localhost", "Origin": "http://pr54.localhost"}).status_code == 405
    assert preview.get("/api/health", headers={"Host": "pr55.localhost"}).json()["error"]["code"] == "bad_host"
    assert preview.get("/api/health", headers={"Host": "evil.example"}).json()["error"]["code"] == "bad_host"
    assert preview.get("/api/health").status_code == 200                      # 127.0.0.1:<port> still works

    plain = _preview_client(deps, None)
    assert plain.get("/api/health", headers={"Host": "pr54.localhost"}).json()["error"]["code"] == "bad_host"


def test_a_preview_name_must_be_a_localhost_name():
    for bad in ("evil.example", "pr54.localhost.evil.example", "localhost", "a b.localhost", "PR54.localhost:abc"):
        with pytest.raises(ValueError):
            Paths.from_env({"JOBHUNT_PUBLIC_HOST": bad}, app_root=Path("/x"))
    assert Paths.from_env({"JOBHUNT_PUBLIC_HOST": "pr54.localhost:8080"}, app_root=Path("/x")).public_host == "pr54.localhost:8080"
    assert Paths.from_env({}, app_root=Path("/x")).public_host is None
