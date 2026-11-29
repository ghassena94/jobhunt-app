"""A daily budget for AI requests (T59, IDEAS #66).

Every AI call of the app goes through the provider `Deps.provider_factory()` returns; `create_app` wraps
that factory once, so `BudgetedProvider.complete_json` is the one place a request can be counted and
stopped. The count is per local calendar day and kept in the store (`app_state.ai_usage`), so a restart
does not reset it. At the limit `AIBudgetReached` is raised *before* the provider is called: nothing is
sent. The limit is a setting (`ai_daily_budget`, 0 = no limit) — raising it lets the day go on.
"""
from __future__ import annotations

import json
import threading
from datetime import date
from typing import Any, Callable

from .ai import AIAuthError, AIError, AIRequest, AIResult, AIUnavailable

STATE_KEY = "ai_usage"
DEFAULT_LIMIT = 40
MAX_LIMIT = 500


class AIBudgetReached(AIError):
    code = "budget_reached"

    def __init__(self, used: int, limit: int):
        super().__init__(f"You have used {used} of {limit} AI requests today — raise the limit in Settings or "
                         "go on tomorrow. Nothing was sent.")
        self.used, self.limit = used, limit


class AiBudget:
    """`limit()`: the setting, read at every request; `today()`: the user's calendar day."""

    def __init__(self, store: Any, *, limit: Callable[[], int], today: Callable[[], date]):
        self.store, self._limit, self._today = store, limit, today
        self._lock = threading.Lock()

    def _used(self, day: str) -> int:
        try:
            saved = json.loads(self.store.get_state(STATE_KEY) or "null")
            used = saved["used"] if saved["day"] == day else 0
            return used if isinstance(used, int) and not isinstance(used, bool) and used >= 0 else 0
        except (ValueError, TypeError, KeyError):
            return 0

    def _write(self, day: str, used: int) -> None:
        self.store.set_state(STATE_KEY, json.dumps({"day": day, "used": used}))

    def usage(self) -> dict[str, Any]:
        """{used, limit, left, day} — `left` is None when there is no limit."""
        day, limit = self._today().isoformat(), max(0, int(self._limit()))
        used = self._used(day)
        return {"used": used, "limit": limit, "left": max(0, limit - used) if limit else None, "day": day}

    def left(self) -> int | None:
        return self.usage()["left"]

    def reached(self) -> AIBudgetReached | None:
        """The error a request would get now, or None while there is budget."""
        now = self.usage()
        return AIBudgetReached(now["used"], now["limit"]) if now["left"] == 0 else None

    def spend(self) -> None:
        """Count one request. Raises AIBudgetReached — and counts nothing — at the limit."""
        with self._lock:
            now = self.usage()
            if now["left"] == 0:
                raise AIBudgetReached(now["used"], now["limit"])
            self._write(now["day"], now["used"] + 1)

    def give_back(self) -> None:
        """A request that never reached a model (no CLI, rejected credentials) is not spent."""
        with self._lock:
            now = self.usage()
            self._write(now["day"], max(0, now["used"] - 1))


class BudgetedProvider:
    """An AIProvider that counts. Everything but `complete_json` is the wrapped provider's."""

    def __init__(self, inner: Any, budget: AiBudget):
        self._inner, self._budget = inner, budget

    def __getattr__(self, name: str) -> Any:
        return getattr(self._inner, name)

    def complete_json(self, req: AIRequest) -> AIResult:
        self._budget.spend()
        try:
            return self._inner.complete_json(req)
        except (AIUnavailable, AIAuthError) as exc:
            if not getattr(exc, "maybe_sent", False):       # a CLI that ran and failed, a 5xx: it may have been worked on
                self._budget.give_back()
            raise


def budgeted(factory: Callable[[], Any], budget: AiBudget) -> Callable[[], Any]:
    """The provider factory with the budget in front of it; wrapping twice changes nothing."""
    if getattr(factory, "_budget", None) is budget:
        return factory

    def with_budget() -> Any:
        provider = factory()
        return provider if isinstance(provider, BudgetedProvider) else BudgetedProvider(provider, budget)

    with_budget._budget = budget            # type: ignore[attr-defined]
    return with_budget
