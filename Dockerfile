# JobHunt in a container: Python deps, git and tectonic. The source tree is NOT copied in. docker-compose.yml
# mounts the whole JobHunting folder at its own absolute path, so the app, data/, the CV repo (../jobHunt) and
# ../reports sit at the same paths they have on the Mac. Paths kept in the database still resolve, and
# Settings can still switch the workspace. A code change takes effect on `./docker.sh restart`; only a
# change to pyproject.toml or uv.lock needs `./docker.sh build`.
FROM python:3.12-slim

ARG TARGETARCH
ARG TECTONIC_VERSION=0.17.0
ARG TECTONIC_SHA256_amd64=8533d07f9ccbd7a65824b9e0459041bca34af1eb33daba48f59215593753a3b7
ARG TECTONIC_SHA256_arm64=b10954a95404f3ab2328d2fa59a5ebab8e657f893fab096f98be8db7c0c979b8

RUN apt-get update \
 && apt-get install -y --no-install-recommends git ca-certificates curl fontconfig \
 && rm -rf /var/lib/apt/lists/* \
 # the mounted repos belong to the Mac user, not root: let git work in them anyway
 && git config --system safe.directory '*'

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

COPY --from=ghcr.io/astral-sh/uv:0.9 /uv /usr/local/bin/uv

# The virtualenv lives outside the mounted tree, so the Mac's own .venv is never touched or used.
ENV UV_PROJECT_ENVIRONMENT=/opt/venv UV_LINK_MODE=copy UV_COMPILE_BYTECODE=1
COPY pyproject.toml uv.lock /tmp/deps/
RUN cd /tmp/deps && uv sync --frozen --no-dev --no-install-project && rm -rf /tmp/deps /root/.cache/uv

ENV PATH=/opt/venv/bin:$PATH \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    JOBHUNT_HOST=0.0.0.0 \
    JOBHUNT_NO_REVEAL=1 \
    JOBHUNT_LOG_LEVEL=info

CMD ["python", "-m", "jobhunt"]
