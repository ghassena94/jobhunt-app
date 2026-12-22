"""T199 — nothing is cut to fit a page. Lead 584 (runs 23 / 24): the user pasted the bullet of a planned project and
asked for it by name; the page overflowed and the app dropped exactly that bullet, without a word. Now a CV may be
longer than a page: the version says how long it is, and "Make it fit on one page" is a request the user makes — one
AI request whose result names every bullet it took out or shortened."""
from jobhunt.ai.fake import FakeProvider
from jobhunt.cv.compile import FakeCompiler
from jobhunt.cv.runs import FIT_REQUEST
from tests.conftest import make_client, make_deps
from tests.test_api_cv import make_cv
from tests.test_api_projects import northwind


def ids(version) -> list[str]:
    return [b["source_id"] for e in version["draft"]["entries"] for b in e["bullets"]]


def test_a_cv_that_is_longer_than_a_page_keeps_every_bullet_and_says_so(paths, clock):
    client = make_client(make_deps(paths, clock, compiler=FakeCompiler(lines_per_page=12)))
    v1 = make_cv(client, northwind(client), language="en")
    assert len(ids(v1)) == 15 and v1["pages"] == 2 and v1["dropped"] == []
    assert any("2 pages long" in line and "nothing was cut" in line for line in v1["outcome"]["applied"])


def test_make_it_fit_is_one_ai_request_and_names_what_it_took_out_and_shortened(paths, clock):
    deps = make_deps(paths, clock, compiler=FakeCompiler(lines_per_page=13))
    client = make_client(deps)
    plain = FakeProvider()

    def shorter(req):                                                   # what the AI answers to "make it fit"
        answer = plain._default(req)
        if req.task == "cv_draft" and FIT_REQUEST in req.user:
            answer["entries"][-1]["bullets"] = []                       # the last project goes …
            answer["entries"][2]["bullets"].pop()                       # … and the last bullet of the first job
            first = answer["entries"][2]["bullets"][0]
            first["text"] = first["text"].split(",")[0] + "."           # … and one is shortened
        return answer

    provider = FakeProvider(shorter)
    deps.provider_factory = lambda: provider
    lead_id = northwind(client)
    v1 = make_cv(client, lead_id, language="en")
    assert v1["pages"] == 2
    asked = len(provider.requests)

    r = client.post(f"/api/cv-versions/{v1['id']}/fit")

    assert r.status_code == 202, r.text
    run = client.get(f"/api/cv-runs/{r.json()['run_id']}").json()
    v2 = client.get(f"/api/cv-versions/{run['version_id']}").json()
    assert len(provider.requests) == asked + 1 and v2["parent_version_id"] == v1["id"] and v2["pages"] == 1
    gone = [b for e in v1["draft"]["entries"] for b in e["bullets"] if b["source_id"] not in ids(v2)]
    assert len(gone) == 2
    applied = "\n".join(v2["outcome"]["applied"])
    for bullet in gone:                                                 # every bullet that left is named
        assert bullet["text"].replace("**", "")[:40] in applied
    assert "Taken out in this version: “" in applied and "Shortened in this version: “" in applied
    assert "pages long" not in applied
    assert client.post("/api/cv-versions/99999/fit").status_code == 404
