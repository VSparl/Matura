# Container image for running the Algonaut orchestration workflows
FROM ghcr.io/astral-sh/uv:python3.14-bookworm-slim

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    PYTHONPATH=/app/src \
    PATH="/root/.local/bin:/app/.venv/bin:$PATH" \
    SYSTEM_PROMPT_BASE=/app/src/matura/prompts \
    SANDBOX_DIR=/sandbox \
    ANALYTICS_OUTPUT_DIR=/analytics

WORKDIR /app

# Add build tools for python packages without prebuilt wheels and install node
RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        build-essential \
        ca-certificates \
        curl \
        gcc \
        git \
        libffi-dev \
        libssl-dev \
        pkg-config \
        gpg \
    && mkdir -p /etc/apt/keyrings \
    && curl -fsSL https://deb.nodesource.com/gpgkey/nodesource-repo.gpg.key | gpg --dearmor -o /etc/apt/keyrings/nodesource.gpg \
    && echo "deb [signed-by=/etc/apt/keyrings/nodesource.gpg] https://deb.nodesource.com/node_22.x nodistro main" > /etc/apt/sources.list.d/nodesource.list \
    && apt-get update \
    && apt-get install -y --no-install-recommends nodejs \
    && rm -rf /var/lib/apt/lists/*

# Install only the runtime dependencies; the application itself is run from
# /app/src so prompt and task Markdown files stay inside the image
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-install-project --no-dev \
    && rm -rf /root/.cache/uv

COPY src ./src
# Apply the local pydantic-ai-harness coder capability patch to the installed
# dependency
RUN cp -f ./src/matura/patches/_capability.py \
        "$(python -c 'import pathlib, pydantic_ai_harness; print(pathlib.Path(pydantic_ai_harness.__file__).parent / "coder" / "_capability.py")')"
# Make source read-only to prevent accidental writes
RUN chmod -R 555 /app/src

# Initialize an isolated uv project in /sandbox so agents can safely run
# `uv add` or `uv run` without colliding with /app/.venv
RUN mkdir -p /sandbox /analytics \
    && uv init --bare --no-readme --python 3.14 /sandbox \
    && uv venv /sandbox/.venv --python 3.14

ENTRYPOINT ["python", "-m"]
CMD ["matura.workflows.tax_calculator.main"]
