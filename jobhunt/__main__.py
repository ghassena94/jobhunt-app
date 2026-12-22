"""`python -m jobhunt` — environment → Deps → uvicorn on 127.0.0.1 (JOBHUNT_HOST to change)."""
from __future__ import annotations

import logging
import os
from pathlib import Path

import uvicorn

from .app import Deps, create_app
from .clock import clock_from_env
from .config import Paths


def main() -> None:
    # JOBHUNT_LOG_LEVEL=info also prints every request (uvicorn's access log); the default stays quiet.
    level = (os.environ.get("JOBHUNT_LOG_LEVEL") or "warning").lower()
    logging.basicConfig(level=logging.DEBUG if level == "debug" else logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    paths = Paths.from_env(os.environ, app_root=Path(__file__).resolve().parent.parent)
    paths.data_dir.mkdir(parents=True, exist_ok=True)
    app = create_app(Deps.for_paths(paths, provider_override=paths.provider_override, env=os.environ,
                                    clock=clock_from_env(os.environ)))
    print(f"JobHunt → http://127.0.0.1:{paths.port}/")
    uvicorn.run(app, host=paths.host, port=paths.port, log_level=level)


if __name__ == "__main__":
    main()
