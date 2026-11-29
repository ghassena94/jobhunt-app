"""Independent review 2 — another site could show the app inside a frame and have the user click
"Make CV" or "Commit & push" without seeing it (clickjacking): no response forbade framing. S2."""
import pytest


@pytest.mark.parametrize("path", ["/", "/api/health", "/api/leads", "/app.css", "/api/no-such-route"])
def test_no_response_may_be_shown_inside_another_sites_frame(client, path):
    response = client.get(path)
    assert response.headers["X-Frame-Options"] == "SAMEORIGIN"
    policy = [part.strip() for part in response.headers["Content-Security-Policy"].split(";")]
    assert "frame-ancestors 'self'" in policy
    assert "form-action 'self'" in policy


def test_refused_requests_carry_the_headers_too(client):
    bad_host = client.get("/api/health", headers={"Host": "evil.example"})
    csrf = client.post("/api/import", json={}, headers={"X-JobHunt": "0"})
    assert (bad_host.status_code, csrf.status_code) == (400, 403)
    for response in (bad_host, csrf):
        assert response.headers["X-Frame-Options"] == "SAMEORIGIN"
        assert response.headers["Referrer-Policy"] == "no-referrer"
