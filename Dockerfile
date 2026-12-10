# The specialist's image: the program and its pinned SDK, and none of a
# team's code. A capability's paths are mounted at /work when it runs.
FROM ghcr.io/astral-sh/uv:python3.13-bookworm-slim

RUN apt-get update && apt-get install -y --no-install-recommends git && rm -rf /var/lib/apt/lists/*

WORKDIR /opt/specialist
COPY pyproject.toml uv.lock README.md ./
COPY src ./src
RUN uv sync --frozen --no-dev

RUN useradd --create-home specialist
USER specialist
WORKDIR /work
ENTRYPOINT ["/opt/specialist/.venv/bin/mainline-specialist"]
