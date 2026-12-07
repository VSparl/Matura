# Matura Project &ndash; Victor Sparleanu

> [!NOTE]
> Development for this project happens on
> [Codeberg](https://codeberg.org/VSparl/Matura) with a mirror on
> [GitHub](https://github.com/VSparl/Matura) strictly for visibility, as well as
  [another mirror](https://git.sparleanu.net/VSparl/Matura) on my personal
  server... Because why not?

This repository contains the source code for my Matura project in informatics at
Kantonsschule Zug. It contains two closely related parts:

- **Algonaut**, a synchronous multi-agent orchestration system that simulates a
  hierarchical company. A CEO agent delegates to team leads, who delegate to
  specialist workers, while every handoff is represented by an explicit task and
  an email-like conversation thread
- **The paper and process journal**, written in Typst under [`writing/`](./writing)

The project is open source under the MIT license.

## Documentation

- [Architecture](docs/architecture.md): orchestration, agents, tools and
  the control flow of one run
- [Configuration](docs/configuration.md): environment variables,
  workflows, Docker and the LiteLLM proxy
- [Analytics](docs/analytics.md): the event stream and exported CSV
  tables
- [AGENTS.md](AGENTS.md): quick orientation for AI coding agents

## Quick start

The project uses [uv](https://docs.astral.sh/uv/) for dependency management,
with [make targets](./docs/configuration.md#make-targets) to install
dependencies and apply patches to some libraries.

```bash
# clone the repository
git clone https://codeberg.org/VSparl/Matura.git ./Matura
cd Matura

# install dependencies and apply local patches
make init

# activate the virtual environment
source ./.venv/bin/activate

# create a local environment file and configure it
cp .env.example .env
```

Algonaut talks to an OpenAI-compatible endpoint exposed by a LiteLLM proxy. A
sample proxy configuration and Docker Compose setup live in `src/matura/proxy/`.
You can also point `LITELLM_API_BASE` at another compatible server.

Run the unit test suite with:

```bash
make test
```

The tests use `unittest` and mock model calls, so they do not require API
credentials or a running proxy.

## Running a workflow

Workflows are ordinary Python modules under `src/matura/workflows/`. Each module
constructs its agents at import time, so `SYSTEM_PROMPT_BASE` and `SANDBOX_DIR`
must be correct before it starts.

All workflows make live model requests when run. It is recommended to start with
`minimal.py` and a small request budget when validating a new proxy or prompt
configuration.

## Running in Docker

The full build instructions are available in the [configuration
docs](./docs/configuration.md#docker). To get up and running as quickly as
possible, set up your `.env` file, make sure the prompt file and workflow name
are set in [`src/matura/workflows/default/main.py`], then run:

```bash
docker compose up --build
```

## Analytics

See the [analytics docs](docs/analytics.md) for the output catalogue and schema
details.

Analytics are enabled by default and exported automatically when an
`Orchestrator` run ends. Set `ANALYTICS_ENABLED=false` to disable collection.
Each run writes an append-only event stream plus projections such as run, agent,
team, model, task, turn, request, tool-call, message, thread and context tables.
Sensitive prompt and message content is omitted unless
`ANALYTICS_CAPTURE_CONTENT=true` is explicitly set.


## Building the paper and journal

The written documents use Typst. To compile the documents to a PDF, the journal
and paper directories have their own makefiles specifying the correct
compilation roots:

```bash
make -C writing/paper pdf
make -C writing/journal pdf
```

While the journal functions as a standalone file, the paper relies on analytics
data to dynamically build the graphs as well as programmatically fill in numbers
and phrases throughout the paper. To point typst to the analytics folders you
want to use for the evaluation, edit the `runs` array in
[`writing/paper/analytics.typ`](./writing/paper/analytics.typ) and make sure
that the `ref-run` variable in
[`writing/paper/main.typ`](./writing/paper/main.typ) points to an existing run
in the array. This repository does not provide dummy analytics data to compile
the paper yourself, so you must first gather at least one run of analytics data
before being able to compile the paper as-is.
