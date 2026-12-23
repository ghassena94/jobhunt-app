# JobHunt in a container — the one setup for everyone (Windows, Linux, macOS): `docker compose up`.
# The image holds Python and the app's dependencies, tectonic (to typeset the CVs), and the two AI command lines a
# subscription logs in to: the Claude Code CLI and the OpenAI Codex CLI (pinned versions). Everything the app keeps
# is in ./data, mounted at /app/data (see docker-compose.yml): database, CV, settings, secrets and the CLI logins.
# A code change needs `docker compose up --build`.
FROM node:22-bookworm-slim AS node

FROM python:3.12-slim

ARG TARGETARCH
ARG TECTONIC_VERSION=0.17.0
ARG TECTONIC_SHA256_amd64=8533d07f9ccbd7a65824b9e0459041bca34af1eb33daba48f59215593753a3b7
ARG TECTONIC_SHA256_arm64=b10954a95404f3ab2328d2fa59a5ebab8e657f893fab096f98be8db7c0c979b8
# The AI command lines. A new version is a change here, tested like any other.
ARG CLAUDE_CODE_VERSION=2.1.357
ARG CODEX_VERSION=0.180.0

RUN apt-get update \
 && apt-get install -y --no-install-recommends ca-certificates curl fontconfig git \
 && rm -rf /var/lib/apt/lists/*

# Pinned static tectonic, checked against the release checksum (the same build CI uses).
RUN set -eu; \
    case "$TARGETARCH" in \
      amd64) triple=x86_64-unknown-linux-musl;  sum="$TECTONIC_SHA256_amd64" ;; \
      arm64) triple=aarch64-unknown-linux-musl; sum="$TECTONIC_SHA256_arm64" ;; \
      *) echo "no tectonic build for $TARGETARCH" >&2; exit 1 ;; \
    esac; \
    curl -fsSLo /tmp/t.tgz "https://github.com/tectonic-typesetting/tectonic/releases/download/tectonic%40${TECTONIC_VERSION}/tectonic-${TECTONIC_VERSION}-${triple}.tar.gz"; \
    echo "$sum  /tmp/t.tgz" | sha256sum -c -; \
    tar xzf /tmp/t.tgz -C /usr/local/bin tectonic; rm /tmp/t.tgz; tectonic --version

# Node (for the two CLIs) from the official image, then the CLIs at their pinned versions.
COPY --from=node /usr/local/bin/node /usr/local/bin/node
COPY --from=node /usr/local/lib/node_modules /usr/local/lib/node_modules
RUN ln -s ../lib/node_modules/npm/bin/npm-cli.js /usr/local/bin/npm \
 && npm install -g --no-fund --no-audit "@anthropic-ai/claude-code@${CLAUDE_CODE_VERSION}" "@openai/codex@${CODEX_VERSION}" \
 && npm cache clean --force && rm -rf /root/.npm \
 && claude --version && codex --version

COPY --from=ghcr.io/astral-sh/uv:0.9 /uv /usr/local/bin/uv

ENV UV_PROJECT_ENVIRONMENT=/opt/venv UV_LINK_MODE=copy UV_COMPILE_BYTECODE=1
COPY pyproject.toml uv.lock /tmp/deps/
RUN cd /tmp/deps && uv sync --frozen --no-dev --no-install-project && rm -rf /tmp/deps /root/.cache/uv

WORKDIR /app
COPY jobhunt /app/jobhunt
COPY docker/entrypoint.sh /usr/local/bin/jobhunt-entrypoint

# The container runs as the user who owns ./data (docker-compose.yml: JOBHUNT_UID, 1000 by default), with its home
# inside data/: the Claude Code and Codex logins (~/.claude, ~/.claude.json, ~/.codex) are kept there and survive
# `docker compose down`. The tectonic bundle is cached in a volume, outside data/.
# A Windows checkout made before .gitattributes may still hold CRLF: "#!/bin/sh\r" cannot start, so strip it here too.
RUN sed -i 's/\r$//' /usr/local/bin/jobhunt-entrypoint && chmod 755 /usr/local/bin/jobhunt-entrypoint \
 && mkdir -p /app/data /cache && chmod 1777 /app/data /cache \
 && git config --system safe.directory '*'
ENV PATH=/opt/venv/bin:$PATH \
    HOME=/app/data/home \
    XDG_CACHE_HOME=/cache \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    JOBHUNT_HOST=0.0.0.0 \
    JOBHUNT_LOG_LEVEL=info

EXPOSE 8765
ENTRYPOINT ["jobhunt-entrypoint"]
CMD ["python", "-m", "jobhunt"]
