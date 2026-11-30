"""Routes for the company's own posting of a LinkedIn-only lead (T183, IDEAS #158) — thin: `careers` does the work.

Every request to a job board is behind a click: `GET` reads what is remembered, `search` asks the boards, `choose`
("this is the job") stores the link with the lead and fetches the posting through the lead's links like "Fetch from
job link" does, `source` remembers the company's careers page. No AI is involved anywhere here."""
from __future__ import annotations

import logging

from fastapi import APIRouter, Request
from pydantic import BaseModel, ConfigDict, Field

from .. import careers
from ..errors import ApiError, not_found
from ..leads.view import shown
from ..posting import MIN_CHARS, PostingError, save_posting

router = APIRouter(prefix="/api")
log = logging.getLogger("jobhunt.careers")
MAX_POSTING = 200_000


class LinkBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    url: str = Field(min_length=1, max_length=1000)


def _lead(deps, lead_id: int) -> dict:
    lead = deps.store.get_lead(lead_id)
    if lead is None:
        raise not_found("Lead")
    return lead


def _search(deps, lead: dict, network: bool) -> dict:
    return careers.search(lead, deps.store, deps.fetch_page if network else None, deps.clock())


@router.get("/leads/{lead_id}/company-posting")
def get_company_posting(lead_id: int, request: Request):
    """What is known about where the company lists this job — from memory; nothing is requested."""
    deps = request.app.state.deps
    return _search(deps, _lead(deps, lead_id), network=False)


@router.post("/leads/{lead_id}/company-posting/search")
def search_company_posting(lead_id: int, request: Request):
    """The click: ask the company's board — or the public boards under the company's name. No AI, never LinkedIn."""
    deps = request.app.state.deps
    return _search(deps, _lead(deps, lead_id), network=True)


@router.put("/leads/{lead_id}/company-posting/source")
def put_source(lead_id: int, body: LinkBody, request: Request):
    """The company's careers page, pasted by the user: remembered for every job of this company."""
    deps = request.app.state.deps
    lead = _lead(deps, lead_id)
    try:
        careers.remember_source(deps.store, lead["company"], body.url, deps.stamp(), origin="user")
    except ValueError as exc:
        raise ApiError(422, "invalid_request", f"url: {exc}") from None
    return _search(deps, lead, network=False)


@router.post("/leads/{lead_id}/company-posting/choose")
def choose_company_posting(lead_id: int, body: LinkBody, request: Request):
    """"This is the job": the link is the lead's from now on (its first — an import does not take it away), a
    board it belongs to is the company's careers source, and the posting is fetched from it like "Fetch from job
    link" does. A page that can not be read: the description the board's listing gave, else `problem` asks for a paste."""
    deps = request.app.state.deps
    lead = _lead(deps, lead_id)
    url = body.url.strip()
    if not careers.pickable(url):
        raise ApiError(422, "invalid_request", "url: a link to the job's page at the company is needed (http or https, not LinkedIn)")
    deps.store.set_lead_link(lead_id, url, deps.stamp())
    if careers.board_of(url):
        careers.remember_source(deps.store, lead["company"], url, deps.stamp(), origin="confirmed")
    lead = deps.store.get_lead(lead_id)
    posting, problem = None, None
    try:
        found = deps.fetch_posting(url)                         # the page that was picked — under the guard, like any job link
        posting = save_posting(deps.store, lead_id, found.text[:MAX_POSTING], "fetched", deps.stamp(), url=found.url,
                               meta=getattr(found, "meta", None))
    except PostingError as exc:
        text = careers.offer_text(deps.store, url, deps.clock())
        if len(text) >= MIN_CHARS:
            posting = save_posting(deps.store, lead_id, text, "fetched", deps.stamp(), url=url)
        else:
            problem = f"Could not read the posting from that page ({exc}). Open it and paste the text here."
    except Exception:
        log.exception("posting fetch crashed for lead %s", lead_id)
        problem = "Could not read the posting. Open the job page and paste the text here."
    return {"lead": shown(deps.store, deps.store.get_lead(lead_id), deps.today()), "posting": posting, "problem": problem,
            "company_posting": _search(deps, deps.store.get_lead(lead_id), network=False),
            "auto_analysis": bool(posting) and request.app.state.auto.consider(lead_id)}


@router.delete("/leads/{lead_id}/company-posting/link")
def remove_link(lead_id: int, request: Request):
    """Not the right job after all: the picked link is taken away from the lead. The posting that was stored stays
    until the user replaces or empties it; the company's careers source stays too."""
    deps = request.app.state.deps
    _lead(deps, lead_id)
    deps.store.delete_lead_link(lead_id)
    lead = deps.store.get_lead(lead_id)
    return {"lead": shown(deps.store, lead, deps.today()), "company_posting": _search(deps, lead, network=False)}


@router.post("/today/best5/company-postings")
def search_best_five(request: Request):
    """One click for the week's five: every open one of them that has no posting and no link the app may read is
    searched for (as the server computes the five now — never a list the page sends). Nothing is stored about a job:
    the user says "this is the job" for each."""
    from .today import _view
    deps = request.app.state.deps
    items = [i for s in _view(deps)["sections"] if s["key"] == "best5" for i in s["items"]]
    results, requests = [], 0
    for item in items:
        lead = deps.store.get_lead(item["lead_id"])
        if lead is None or item.get("state", "open") != "open" or deps.store.get_posting(lead["id"]) or not careers.eligible(lead):
            continue
        found = _search(deps, lead, network=True)
        requests += found["requests"]
        results.append({"lead_id": lead["id"], "title": lead["title"], **found})
    return {"results": results, "requests": requests}
