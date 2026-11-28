"""Routes of the enhancements around a Posting: fit analysis and keyword coverage."""
from __future__ import annotations

from fastapi import APIRouter, Request

from ..ai import AIError
from ..analysis import analyse_fit, bank_coverage, cv_plain_text, keyword_coverage
from ..cv.draft import CvDraft
from ..cv.pipeline import LeadInfo
from ..errors import ApiError, not_found
from ..profile import ProfileError, load_profile

router = APIRouter(prefix="/api")


def ai_failed(exc: AIError) -> ApiError:
    """A provider problem of a synchronous call, as the error envelope."""
    return ApiError(409 if exc.code == "no_provider" else 502, exc.code, exc.user_message)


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
        profile = load_profile(deps.cv_repo(), version["category"])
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
    posting = deps.store.get_posting(lead_id)
    if posting is None:
        raise ApiError(409, "no_posting", "Paste or fetch the job posting first — the analysis reads it.")
    try:
        profile = load_profile(deps.cv_repo(), lead["category"])
        analysis, result = analyse_fit(
            LeadInfo(company=lead["company"], title=lead["title"], label=lead["label"], location=lead["location"]),
            posting["text"], profile, deps.provider_factory())
    except ProfileError as exc:
        raise ApiError(409, "profile_error", f"Your bullet bank could not be read: {exc}") from None
    except AIError as exc:
        raise ai_failed(exc) from None
    stored = deps.store.add_analysis(lead_id, analysis.model_dump(), result.model,
                                     deps.clock().isoformat(timespec="seconds"))
    return {"analysis": with_bank_coverage(stored, deps, lead["category"])}
