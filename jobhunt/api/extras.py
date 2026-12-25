"""Routes of the enhancements around a Posting: fit analysis and keyword coverage."""
from __future__ import annotations

from fastapi import APIRouter, Request

from ..ai import AIError
from ..analysis import NoPosting, bank_coverage, cv_plain_text, keyword_coverage, run_fit_analysis
from ..cv.draft import CvDraft
from ..errors import ApiError, not_found
from ..profile import ProfileError, load_profile

router = APIRouter(prefix="/api")


def ai_failed(exc: AIError) -> ApiError:
    """A provider problem of a synchronous call, as the error envelope."""
    status = {"no_provider": 409, "budget_reached": 429}.get(exc.code, 502)      # 429: the app's own daily limit
    return ApiError(status, exc.code, exc.user_message)


def with_bank_coverage(analysis: dict | None, deps, category: str) -> dict | None:
    """The stored analysis plus which of its keywords the Bank has (computed when read)."""
    if analysis is None:
        return None
    try:
        coverage = bank_coverage(analysis.get("keywords", []), load_profile(deps.cv_repo(), category))
    except (ProfileError, OSError):
        coverage = None
    return {**analysis, "keyword_coverage": coverage}


def version_coverage(version: dict, deps) -> dict | None:
    """Keyword coverage of a CV version against the lead's latest analysis; None without one."""
    analysis = deps.store.latest_analysis(version["lead_id"])
    if analysis is None:
        return None
    try:
        profile = load_profile(deps.cv_repo(), version["category"]).with_cv(version["draft"])
    except (ProfileError, OSError):
        return None
    return keyword_coverage(analysis.get("keywords", []), cv_plain_text(CvDraft.model_validate(version["draft"]), profile),
                            profile)


@router.post("/leads/{lead_id}/analysis")
def analyse(lead_id: int, request: Request):
    deps = request.app.state.deps
    lead = deps.store.get_lead(lead_id)
    if lead is None:
        raise not_found("Lead")
    try:
        stored = run_fit_analysis(lead_id, store=deps.store, cv_repo=deps.cv_repo(), provider=deps.provider_factory(),
                                  now=deps.stamp(), candidate=deps.candidate(), targets=deps.targets())
    except NoPosting:
        raise ApiError(409, "no_posting", "Paste or fetch the job posting first — the analysis reads it.") from None
    except ProfileError as exc:
        raise ApiError(409, "profile_error", f"Your bullet bank could not be read: {exc}") from None
    except AIError as exc:
        raise ai_failed(exc) from None
    return {"analysis": with_bank_coverage(stored, deps, lead["category"])}
