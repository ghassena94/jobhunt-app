"""Where things live. `Paths` is built once (from the environment) at the composition root."""
from __future__ import annotations

import json
import logging
import os
import re
import tempfile
import traceback
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal, Mapping, get_args

from pydantic import BaseModel, ConfigDict, ValidationError, ValidationInfo, field_validator

from .targets import Target, Targets

DEFAULT_PORT = 8765


@dataclass(frozen=True)
class Paths:
    """Everything the app keeps is in one folder, `data/` (gitignored; mounted into the Docker container): the
    database, the generated CVs, the CV repo (`data/cv_repo`), the settings and secrets (`data/settings`) and the
    logins of the AI command lines (`data/home` inside Docker)."""

    app_root: Path
    home: Path                      # settings and secrets: data/settings (config.json 0600, inbox_token, alert state)
    data_dir: Path                  # jobhunt.db, cv/, build/
    cv_repo: Path                   # the CV repo: data/cv_repo (read; written only by "Add to bank" and the CV import)
    port: int = DEFAULT_PORT
    host: str = "127.0.0.1"                 # the address uvicorn binds (JOBHUNT_HOST; 0.0.0.0 inside Docker only)
    public_host: str | None = None          # one more name the app answers to, `pr54.localhost` (JOBHUNT_PUBLIC_HOST;
                                            # only scripts/dev/try-pr.sh sets it, and only a *.localhost name)
    claude_bin: str = "claude"
    codex_bin: str = "codex"                # OpenAI's Codex CLI ("Use my ChatGPT subscription"; JOBHUNT_CODEX_BIN)
    tectonic_bin: str = "tectonic"
    provider_override: str | None = None    # JOBHUNT_PROVIDER=fake (tests, smoke)
    no_fetch: bool = False                  # JOBHUNT_NO_FETCH=1: never request a job link (tests, smoke, offline)

    @classmethod
    def from_env(cls, env: Mapping[str, str], app_root: Path) -> "Paths":
        """`data/` beside the app unless JOBHUNT_DATA_DIR says otherwise; the CV repo and the settings inside it
        (JOBHUNT_CV_REPO and JOBHUNT_HOME move them — for tests and the smoke run)."""
        def path(var: str, default: Path) -> Path:
            return Path(env[var]).expanduser() if env.get(var) else default

        data_dir = path("JOBHUNT_DATA_DIR", app_root / "data")
        return cls(
            app_root=app_root,
            home=path("JOBHUNT_HOME", data_dir / "settings"),
            data_dir=data_dir,
            cv_repo=path("JOBHUNT_CV_REPO", data_dir / "cv_repo"),
            port=int(env.get("JOBHUNT_PORT") or DEFAULT_PORT),
            host=env.get("JOBHUNT_HOST") or "127.0.0.1",
            public_host=public_host_of(env.get("JOBHUNT_PUBLIC_HOST") or None),
            claude_bin=env.get("JOBHUNT_CLAUDE_BIN") or "claude",
            codex_bin=env.get("JOBHUNT_CODEX_BIN") or "codex",
            tectonic_bin=env.get("JOBHUNT_TECTONIC_BIN") or "tectonic",
            provider_override=env.get("JOBHUNT_PROVIDER") or None,
            no_fetch=env.get("JOBHUNT_NO_FETCH", "") not in ("", "0"),
        )

    @property
    def db_path(self) -> Path:
        return self.data_dir / "jobhunt.db"


_PREVIEW_NAME = re.compile(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.localhost(?::[0-9]{1,5})?")


def public_host_of(value: str | None) -> str | None:
    """JOBHUNT_PUBLIC_HOST as the Host header carries it: a `*.localhost` name (browsers send those to this computer
    only, so the DNS-rebinding guard holds), with a port when the proxy is not on 80. Raises ValueError for anything else."""
    if value is None:
        return None
    if not _PREVIEW_NAME.fullmatch(value):
        raise ValueError(f"JOBHUNT_PUBLIC_HOST must be a name like pr54.localhost, not {value[:80]!r}")
    return value


# What only the user knows about an application (start, hours, pay …), stated in a cover letter. One line each; empty = not stated.
FACT_NAMES = ("earliest_start", "hours_per_week", "pay", "notice", "remote")
REQUIRED_FACTS = ("earliest_start", "hours_per_week", "remote")     # what Today asks for until it is set
MAX_FACT_CHARS = 120

DEFAULT_AI_BUDGET = 40          # a first CV and its letter are 2–4 requests: about ten jobs a day
MAX_AI_BUDGET = 500
DEFAULT_WEEKLY_GOAL, MAX_WEEKLY_GOAL = 5, 50

MODELS = ("claude-fable-5-2", "claude-opus-5-5", "claude-sonnet-5-5", "claude-haiku-5-5")   # best first; the user picks one
DEFAULT_MODEL = MODELS[0]
# The Codex models a ChatGPT plan can use (developers.openai.com/codex/models, 23 Dec 2026); the first is the default.
CODEX_MODELS = ("gpt-6.2-sol", "gpt-6.3-astra", "gpt-6-luna")
Provider = Literal["anthropic", "claude_cli", "codex_cli"]


def models_for(provider: str | None) -> tuple[str, ...]:
    """The models the provider offers: Codex has OpenAI's, the other two Claude's."""
    return CODEX_MODELS if provider == "codex_cli" else MODELS


class Config(BaseModel):
    """The content of data/settings/config.json. The key never appears in repr/str. A key the app no longer has (the
    git token, the Overleaf workspace, the fact-check switches, the CV-repo path and "pull on start") is dropped when
    the file is read."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    provider: Provider | None = None
    anthropic_api_key: str | None = None
    model: str = DEFAULT_MODEL
    gmail_address: str | None = None            # the mailbox the job alerts go to
    gmail_app_password: str | None = None       # its Google app password (this file is 0600)
    # The Profile (candidate.CandidateProfile): where, how many hours, which languages — working-student jobs only
    alert_places: list[str] = []            # the places: an alert job in one of them is kept; none and no remote: every job
    alert_remote: bool = False              # a job that is remote in `remote_country` is kept too
    remote_country: str = "Germany"
    max_hours: int = 20                     # hours per week the candidate can work during the semester
    languages: list[str] = ["German", "English"]   # the languages the candidate works in
    student_level: Literal["Bachelor", "Master"] = "Master"   # what the AI prompts call the candidate
    targets: tuple[Target, ...] = ()        # what the candidate is looking for, the most important first (targets.py)
    profile_confirmed: bool = False         # the Profile was saved once (first-run setup, step 3)
    auto_analyse: bool = True               # fit analysis of saved jobs without a click
    application_facts: dict[str, str] = {}  # FACT_NAMES → text; only stated facts are kept
    ai_daily_budget: int = DEFAULT_AI_BUDGET  # AI requests per calendar day; 0 = no limit
    weekly_goal: int = DEFAULT_WEEKLY_GOAL    # applications to send per week, shown in Today; 0 = no goal
    default_language: Literal["auto", "en", "de"] = "auto"   # what "Auto" means: the posting's language, or always this one
    ai_tested: Provider | None = None   # the provider whose "Test connection" last succeeded
    cv_layout: dict = {"link_labels": {}, "section_titles": {}, "contact": {}}   # link texts, section titles, address and phone of every CV: cv.layout.Layout as a dict

    @field_validator("cv_layout", mode="before")
    @classmethod
    def _a_plain_layout(cls, value: Any) -> dict:
        from .cv.layout import Layout
        if not isinstance(value, dict):
            raise ValueError("must be an object with link_labels and section_titles")
        return Layout.parse(value).model_dump()

    @field_validator("targets")
    @classmethod
    def _targets(cls, value: tuple[Target, ...]) -> tuple[Target, ...]:
        return Targets(items=value).items

    @field_validator("alert_places", mode="before")
    @classmethod
    def _places(cls, value: Any) -> list[str]:
        if not isinstance(value, list) or not all(isinstance(p, str) for p in value):
            raise ValueError("must be a list of places")
        places = list(dict.fromkeys(p.strip() for p in value if p.strip()))
        if len(places) > 30 or any(len(p) > 60 for p in places):
            raise ValueError("at most 30 places of at most 60 characters")
        return places

    @field_validator("languages", mode="before")
    @classmethod
    def _languages(cls, value: Any) -> list[str]:
        if not isinstance(value, list) or not all(isinstance(p, str) for p in value):
            raise ValueError("must be a list of languages")
        languages = list(dict.fromkeys(p.strip() for p in value if p.strip()))
        if len(languages) > 10 or any(len(p) > 40 for p in languages):
            raise ValueError("at most 10 languages of at most 40 characters")
        return languages

    @field_validator("remote_country", mode="before")
    @classmethod
    def _country(cls, value: Any) -> str:
        if not isinstance(value, str) or not value.strip() or len(value.strip()) > 60:
            raise ValueError("a country name of at most 60 characters")
        return value.strip()

    @field_validator("max_hours", mode="before")
    @classmethod
    def _hours(cls, value: Any) -> int:
        if isinstance(value, bool) or not isinstance(value, int) or not 1 <= value <= 20:
            raise ValueError("a whole number of hours from 1 to 20 (a working student works at most 20 h a week)")
        return value

    @field_validator("alert_remote", "auto_analyse", "profile_confirmed", mode="before")
    @classmethod
    def _really_a_switch(cls, value: Any) -> bool:
        if not isinstance(value, bool):
            raise ValueError("must be true or false")
        return value

    @field_validator("ai_daily_budget", mode="before")
    @classmethod
    def _budget_in_range(cls, value: Any) -> int:
        if isinstance(value, bool) or not isinstance(value, int) or not 0 <= value <= MAX_AI_BUDGET:
            raise ValueError(f"a whole number from 0 (no limit) to {MAX_AI_BUDGET}")
        return value

    @field_validator("weekly_goal", mode="before")
    @classmethod
    def _goal_in_range(cls, value: Any) -> int:
        if isinstance(value, bool) or not isinstance(value, int) or not 0 <= value <= MAX_WEEKLY_GOAL:
            raise ValueError(f"a whole number from 0 (no goal) to {MAX_WEEKLY_GOAL}")
        return value

    @field_validator("application_facts", mode="before")
    @classmethod
    def _clean_facts(cls, value: Any) -> dict[str, str]:
        if not isinstance(value, dict):
            raise ValueError("must be an object of facts")
        out = {}
        for name, text in value.items():
            if name not in FACT_NAMES:
                raise ValueError(f"unknown fact — choose from {', '.join(FACT_NAMES)}")
            if not isinstance(text, str) or len(text.strip()) > MAX_FACT_CHARS or any(c in text.strip() for c in "\r\n"):
                raise ValueError(f"a fact is one line of at most {MAX_FACT_CHARS} characters")
            if text.strip():
                out[name] = text.strip()
        return {name: out[name] for name in FACT_NAMES if name in out}

    @field_validator("model")
    @classmethod
    def _known_model(cls, value: str, info: ValidationInfo) -> str:
        allowed = models_for(info.data.get("provider"))         # `provider` is declared before `model`
        if value not in allowed:
            raise ValueError(f"unknown model — choose one of {', '.join(allowed)}")
        return value

    def __repr__(self) -> str:
        key = "***" if self.anthropic_api_key else None
        return (f"Config(provider={self.provider!r}, anthropic_api_key={key!r}, model={self.model!r}, "
                f"auto_analyse={self.auto_analyse!r}, "
                f"application_facts={self.application_facts!r}, ai_daily_budget={self.ai_daily_budget!r}, "
                f"default_language={self.default_language!r})")

    __str__ = __repr__


# ---- secrets -----------------------------------------------------------------------------------

KEY_SHAPE = re.compile(r"^sk-ant-[A-Za-z0-9_-]{10,}$")
_KEY_IN_TEXT = re.compile(r"sk-ant-[A-Za-z0-9_-]+")

_KNOWN_SECRETS: set[str] = set()        # secrets the app has handled in this process: masked whatever their shape


def remember_secret(value: str | None) -> None:
    """A secret the app holds: from now on it is masked in every log line and in `redact`."""
    if value and len(value) >= 8:
        _KNOWN_SECRETS.add(value)


def has_secret(text: str) -> bool:
    return "sk-ant-" in text or any(secret in text for secret in _KNOWN_SECRETS)


def redact(text: str) -> str:
    """No Anthropic key and no secret the app holds survives in text that is logged or shown."""
    for secret in sorted(_KNOWN_SECRETS, key=len, reverse=True):
        text = text.replace(secret, "***")
    return _KEY_IN_TEXT.sub("sk-ant-***", text)


def key_hint(key: str) -> str:
    return f"{key[:7]}…{key[-4:]}"


def install_log_redaction() -> None:
    """Every log record of the process has keys masked, whatever logger or handler it goes through."""
    current = logging.getLogRecordFactory()
    if getattr(current, "_jobhunt_redacting", False):
        return

    def factory(*args: Any, **kwargs: Any) -> logging.LogRecord:
        record = current(*args, **kwargs)
        # The traceback under a `log.exception` is text of the record too: it is written out
        # here, masked, and kept as `exc_text` — which every Formatter prints instead of formatting again.
        if record.exc_info and record.exc_info[0] is not None and not record.exc_text:
            try:
                text = "".join(traceback.format_exception(*record.exc_info)).rstrip("\n")
            except Exception:
                text = ""
            if has_secret(text):
                record.exc_text = redact(text)
        if record.stack_info and has_secret(record.stack_info):
            record.stack_info = redact(record.stack_info)
        try:
            message = record.getMessage()
        except Exception:
            return record
        if has_secret(message):
            record.msg, record.args = redact(message), None
        return record

    factory._jobhunt_redacting = True           # type: ignore[attr-defined]
    logging.setLogRecordFactory(factory)


def _chmod(path: Path | str, mode: int) -> None:
    """Owner-only modes. A folder shared from Windows into Docker may not keep Unix modes: there the call is
    refused or ignored, and the file still is only in data/ (which the README says never to share)."""
    try:
        os.chmod(path, mode)
    except OSError:
        pass


def private_dir(path: Path) -> None:
    """`path` made (with its parents) and set to 0700."""
    Path(path).mkdir(parents=True, exist_ok=True)
    _chmod(path, 0o700)


SECRET_FIELDS = ("anthropic_api_key", "gmail_address", "gmail_app_password")


def valid_fields(known: Mapping[str, Any]) -> tuple[Config | None, list[str]]:
    """Settings by name (Config's own fields only) as a Config, each invalid one left out so that it takes its
    default, and the names left out. A rule across fields that no single field explains keeps only the secrets;
    None when not even they are valid."""
    known, dropped = dict(known), []
    for _ in range(len(known) + 1):
        try:
            return Config.model_validate(known), dropped
        except ValidationError as exc:
            bad = {str(e["loc"][0]) for e in exc.errors() if e["loc"] and str(e["loc"][0]) in known}
            if not bad:
                bad = set(known) - set(SECRET_FIELDS)
                if not bad:
                    break
            dropped += sorted(bad)
            known = {k: v for k, v in known.items() if k not in bad}
    return None, dropped


class ConfigStore:
    """data/settings/config.json (0600, dir 0700). The only place the API key and the mailbox password are written.

    `load()` is the effective configuration (a missing key falls back to ANTHROPIC_API_KEY of the
    environment given at construction); `public_view()` is the only thing a router may return.
    """

    def __init__(self, home: Path, env: Mapping[str, str] | None = None):
        self.home = Path(home)
        self.path = self.home / "config.json"
        self._env_key = ((env or {}).get("ANTHROPIC_API_KEY") or "").strip() or None

    def _saved(self) -> Config:
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
            fields = {k: v for k, v in data.items() if k in Config.model_fields}
            # A model the provider no longer lists (OpenAI's ids change) is not a broken file: only that field
            # falls back to the provider's default — the key, the password and the rest stay as saved
            provider = fields.get("provider")
            if "model" in fields and provider in (None, *get_args(Provider)) and fields["model"] not in models_for(provider):
                fields["model"] = models_for(provider)[0]
            saved = Config.model_validate(fields)
        except (OSError, ValueError, AttributeError):           # missing, unreadable, not JSON, not a valid config
            return self._field_by_field()
        if set(data) - set(Config.model_fields):                # a key of an older version (the git token among them):
            try:                                                # the file is written once without it
                self._write(saved)
            except OSError:
                pass
        return saved

    def load(self) -> Config:
        saved = self._saved()
        if saved.anthropic_api_key or not self._env_key:
            return saved
        return saved.model_copy(update={"anthropic_api_key": self._env_key})

    def _field_by_field(self) -> Config:
        """config.json when it does not validate as a whole: one invalid value (an unknown provider, a bad level,
        a hand edit) takes its default alone — the key, the mailbox password and every valid value stay, also
        through the next save. Missing, unreadable or not a settings object: the defaults."""
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return Config()
        if not isinstance(data, dict):
            return Config()
        config, _ = valid_fields({k: v for k, v in data.items() if k in Config.model_fields})
        return config or Config()

    def update(self, **changes: Any) -> Config:
        """Change the given fields and write the file atomically. `anthropic_api_key=""` deletes the
        key. Raises ValueError for an unknown field, model or provider, or a malformed key."""
        if "anthropic_api_key" in changes:
            key = (changes["anthropic_api_key"] or "").strip()
            if key and not KEY_SHAPE.match(key):
                raise ValueError("that does not look like an Anthropic API key (it starts with sk-ant-)")
            changes["anthropic_api_key"] = key or None
        # A test proves one provider with one key — choosing another, or another key, is not proved by it
        if ("provider" in changes or "anthropic_api_key" in changes) and "ai_tested" not in changes:
            before = self._saved()
            if (changes.get("provider", before.provider) != before.provider
                    or changes.get("anthropic_api_key", before.anthropic_api_key) != before.anthropic_api_key):
                changes["ai_tested"] = None
        # Another provider may not offer the model: then it gets its own default
        if "provider" in changes and "model" not in changes:
            if self._saved().model not in models_for(changes["provider"]):
                changes["model"] = models_for(changes["provider"])[0]
        try:
            saved = Config.model_validate({**self._saved().model_dump(), **changes})
        except ValidationError as exc:
            first = exc.errors()[0]
            where = ".".join(str(p) for p in first["loc"]) or "settings"
            raise ValueError(f"{where}: {first['msg']}") from None     # never echo the input
        self._write(saved)
        return self.load()

    def _write(self, saved: Config) -> None:
        """Write the file atomically, 0600 in a 0700 folder."""
        private_dir(self.home)
        fd, tmp = tempfile.mkstemp(dir=self.home, prefix=".config-", suffix=".tmp")   # created 0600
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump(saved.model_dump(), f, indent=1)
            _chmod(tmp, 0o600)
            os.replace(tmp, self.path)
        except BaseException:
            Path(tmp).unlink(missing_ok=True)
            raise

    def inbox_token(self) -> str:
        """The per-install secret of the browser bookmarklet (data/settings/inbox_token, 0600); made on
        first use. It is not part of `public_view()`."""
        path = self.home / "inbox_token"
        try:
            token = path.read_text(encoding="utf-8").strip()
            if len(token) >= 20:
                return token
        except OSError:
            pass
        import secrets
        token = secrets.token_urlsafe(24)
        private_dir(self.home)
        fd, tmp = tempfile.mkstemp(dir=self.home, prefix=".token-", suffix=".tmp")    # created 0600
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(token + "\n")
        os.replace(tmp, path)
        return token

    def public_view(self) -> dict[str, Any]:
        saved, effective = self._saved(), self.load()
        key = effective.anthropic_api_key
        source = "config" if saved.anthropic_api_key else "env" if key else "none"
        return {"provider": effective.provider, "model": effective.model, "has_key": bool(key),
                "key_hint": key_hint(key) if key else None, "key_source": source,
                "alert_places": effective.alert_places, "alert_remote": effective.alert_remote,
                "remote_country": effective.remote_country, "max_hours": effective.max_hours, "languages": effective.languages,
                "student_level": effective.student_level,
                "auto_analyse": effective.auto_analyse, "ai_daily_budget": effective.ai_daily_budget, "weekly_goal": effective.weekly_goal,
                "default_language": effective.default_language,
                "ai_tested": effective.provider is not None and effective.ai_tested == effective.provider,
                "cv_layout": effective.cv_layout, "gmail_address": effective.gmail_address,
                "application_facts": {name: effective.application_facts.get(name, "") for name in FACT_NAMES}}
