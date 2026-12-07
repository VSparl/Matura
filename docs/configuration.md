# Configuration

All runtime configuration is read by `matura.core.setup.Settings` from process
environment variables and, when present, the `.env` file in the working
directory. To configure the project, start from the provided `.env.example`.

## Environment variables

| Variable | Default | Description |
| --- | --- | --- |
| `LITELLM_API_KEY` | `litellm-placeholder` | Client key sent to the LiteLLM proxy |
| `LITELLM_API_BASE` | `http://127.0.0.1:4000` | OpenAI-compatible proxy base URL |
| `SYSTEM_PROMPT_BASE` | `src/matura/prompts` from the repository root | Directory containing prompt templates |
| `SANDBOX_DIR` | `sandbox` | Writable workspace exposed to file-system and coding tools |
| `MAX_REQUESTS_PER_RUN` | `50` | Request cap per agent attempt; set to `-1` to disable |
| `MAX_ORCHESTRATOR_CYCLES` | `50` | Maximum orchestration turns; set to `-1` to disable |
| `ANALYTICS_ENABLED` | `true` | Enable the analytics recorder |
| `ANALYTICS_OUTPUT_DIR` | `analytics` | Base directory for exported analytics data |
| `ANALYTICS_CAPTURE_CONTENT` | `false` | Include prompt and message content in exports |
| `ANALYTICS_MAX_PAYLOAD_CHARS` | `2000` | Maximum stored payload excerpt length |
| `ANALYTICS_INCLUDE_EVENTS` | `true` | Write the canonical `events.csv` table |
| `LOG_LEVEL` | `INFO` | `DEBUG`, `INFO`, `WARNING`, `ERROR` or `FATAL` |
| `LOG_PATH` | unset (&rarr; disabled) | Optional file log path; file logging is disabled when unset |
| `NTFY_URL` | unset (&rarr; disabled) | Optional ntfy endpoint for completion notifications |

Path variables are expanded and resolved to absolute paths during validation.
`MAX_REQUESTS_PER_RUN` and `MAX_ORCHESTRATOR_CYCLES` accept `-1` as an explicit
"no limit" value; other negative values are rejected.

## LiteLLM proxy

The client speaks the OpenAI API through a LiteLLM proxy. A local example is in
`src/matura/proxy/`:

- `docker-compose.yml` starts LiteLLM and PostgreSQL
- `data/config.yaml` defines the model aliases used by workflows
- `.env.example` lists the proxy's own keys and credentials
- `README.md` documents the proxy-specific startup steps

The alias names in the workflow files must exist in the proxy configuration. The
full workflow currently uses aliases such as `general-small`, `general-medium`,
`general-large`, `coding-small`, `coding-medium` and `coding-large`.

The application does not start the proxy automatically. Either start the sample
proxy separately or point `LITELLM_API_BASE` at another compatible endpoint.

## Choosing a workflow

Each workflow is a Python module with a module-level `orchestrator`. Run one
from the repository root after dependencies are installed, for example:

```bash
uv run python -m matura.workflows.default.main
```

Make sure to adapt the global variables at the top of the module with the target
prompt file (`BRIEF_FILENAME`) and the desired workflow name for the analytics
files (`WORKFLOW_NAME`).

The `MATURA_WORKFLOW` environment variable is only interpreted by Docker
Compose. Outside Docker, use `python -m` directly. The default Docker command is
`matura.workflows.default.main`.

Workflows build their agents at import time. Keep `SYSTEM_PROMPT_BASE` pointed at
`<repository>/src/matura/prompts` and make sure `SANDBOX_DIR` is writable before
starting one.

## Docker

Simply use `docker compose up` to use the configuration specified in the
`docker-compose.yml` file (or additionally the `.env` file). To overwrite any
parameter for a specific run, prepend the environment variable:

```bash
MATURA_WORKFLOW=matura.workflows.default.main docker compose up
```

Docker will automatically build the image if it's not present on the system. If
you wish to explicitly reuild the image (e.g. if you made changes to the
source), use the `--build` flag to force docker to do so.

`docker-compose.yml` in its default configuration mounts `./sandbox` at
`/sandbox` and `./analytics` at `/analytics`. It runs with host networking so
`LITELLM_API_BASE=http://127.0.0.1:4000` can reach a proxy on the host.

### Cross-architecture images

The Makefile can build and load a native image or produce a transferable archive
for another architecture:

```bash
make build-x86   # linux/amd64
make build-arm   # linux/arm64
```

A native build is loaded as `algonaut:latest`. A cross-build writes
`algonaut-x86.tar.gz` or `algonaut-arm.tar.gz` instead. Transfer the archive to
the target machine, then load it with:

```bash
docker load < algonaut-*.tar.gz
```

Cross-architecture builds require Docker buildx with emulation support for the
target platform.

## Make targets

For most actions requiring multiple commands, the Makefile provides a quick and
standardised way of achieving them. To view the available make targets along
with their explanations, simply run `make` without any arguments (or `make help`).
