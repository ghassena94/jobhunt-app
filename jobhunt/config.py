"""Where things live. `Paths` is built once (from the environment) at the composition root."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Literal, Mapping

from pydantic import BaseModel, ConfigDict

DEFAULT_PORT = 8765


@dataclass(frozen=True)
class Paths:
    app_root: Path
    home: Path                      # secrets: ~/.jobhunt
    data_dir: Path                  # jobhunt.db, cv/, build/
    cv_repo: Path                   # the CV repo (read; writes only under application_cvs/)
    reports_dir: Path
    port: int = DEFAULT_PORT
    claude_bin: str = "claude"
    tectonic_bin: str = "tectonic"
    provider_override: str | None = None    # JOBHUNT_PROVIDER=fake (tests, smoke)

    @classmethod
    def from_env(cls, env: Mapping[str, str], app_root: Path) -> "Paths":
        def path(var: str, default: Path) -> Path:
            return Path(env[var]).expanduser() if env.get(var) else default

        user_home = Path(env["HOME"]) if env.get("HOME") else Path.home()
        return cls(
            app_root=app_root,
            home=path("JOBHUNT_HOME", user_home / ".jobhunt"),
            data_dir=path("JOBHUNT_DATA_DIR", app_root / "data"),
            cv_repo=path("JOBHUNT_CV_REPO", app_root.parent / "cv_auto_edit"),
            reports_dir=path("JOBHUNT_REPORTS_DIR", app_root.parent / "reports"),
            port=int(env.get("JOBHUNT_PORT") or DEFAULT_PORT),
            claude_bin=env.get("JOBHUNT_CLAUDE_BIN") or "claude",
            tectonic_bin=env.get("JOBHUNT_TECTONIC_BIN") or "tectonic",
            provider_override=env.get("JOBHUNT_PROVIDER") or None,
        )

    @property
    def db_path(self) -> Path:
        return self.data_dir / "jobhunt.db"


MODELS = ("claude-fable-5-2", "claude-opus-5-5", "claude-sonnet-5-5")
DEFAULT_MODEL = MODELS[0]


class Config(BaseModel):
    """The content of ~/.jobhunt/config.json. The key never appears in repr/str."""

    model_config = ConfigDict(frozen=True)

    provider: Literal["anthropic", "claude_cli"] | None = None
    anthropic_api_key: str | None = None
    model: str = DEFAULT_MODEL
    cv_repo: str | None = None
    pull_on_start: bool = True

    def __repr__(self) -> str:
        key = "***" if self.anthropic_api_key else None
        return (f"Config(provider={self.provider!r}, anthropic_api_key={key!r}, model={self.model!r}, "
                f"cv_repo={self.cv_repo!r}, pull_on_start={self.pull_on_start!r})")

    __str__ = __repr__
