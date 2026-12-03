# Containerized OurAirports ETL pipeline.
# Build: docker build -t ourairports-etl .
FROM python:3.13-slim

# Install uv (pinned) from its official image
COPY --from=ghcr.io/astral-sh/uv:0.13.4 /uv /uvx /bin/

WORKDIR /app

ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    PYTHONUNBUFFERED=1 \
    PATH="/app/.venv/bin:$PATH"

# Install locked dependencies first so this layer is cached between code changes.
# Dev dependencies (pytest) are included so tests can run inside the container.
COPY pyproject.toml uv.lock ./
RUN uv sync --locked --no-install-project

# Copy the application, tests, sample input, and expected output
COPY README.md ./
COPY src ./src
COPY tests ./tests
COPY data ./data
COPY expected ./expected
RUN uv sync --locked

# Results are written here; mount a host folder to keep them after exit
VOLUME ["/app/output"]

CMD ["ourairports-etl"]
