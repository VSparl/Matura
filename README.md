# Matura Project &mdash; Victor Sparleanu

> [!NOTE]
> Development for this project happens on
> [Codeberg](https://codeberg.org/VSparl/Matura) with a mirror on
> [GitHub](https://github.com/VSparl/Matura) strictly for visibility.

This repository contains the source code for my Matura project in informatics at
Kantonsschule Zug.

## Running the agents in Docker

The agent runtime can run entirely inside a container. Prompts and workflow
task files are baked into the image; only the agent workspace and analytics
exports are shared with the host.

The MAS can run entirely inside a Docker container. Prompts and workflows are baked into the image as they require

```bash
# add your LiteLLM credentials to .env first
docker compose up --build
```

This creates and uses two host directories:

- `./sandbox`: the writable workspace used by the file-system and coding tools
- `./analytics`: the destination for per-run CSV/HTML analytics exports

The default workflow uses file in `src/matura/workflows/default/brief.md` as the
only task provided to the CEO node. Select another packaged workflow with the
`MATURA_WORKFLOW` environment variable, for example:

```bash
MATURA_WORKFLOW=matura.workflows.full docker compose up --build
```

## Building the Docker image for another architecture

The image can be built and loaded locally with the architecture-specific make
targets:

```bash
make build-x86   # linux/amd64
make build-arm   # linux/arm64
```

When the requested architecture matches the host, the image is loaded into the
local Docker daemon as `algonaut:latest`. When it does not match, Docker
buildx writes a compressed `algonaut-x86.tar.gz` or `algonaut-arm.tar.gz` file
in the project root instead. The cross-built image is not loaded into the local
daemon; transfer the archive and load it on the target machine with:

```bash
docker load < algonaut-*.tar.gz
```

Cross-architecture builds require Docker buildx with emulation support for the
target platform.

## Setup

You can install the required python version and dependencies using `uv`:

```bash
# clone the repository
git clone https://codeberg.org/VSparl/Matura.git ./Algonaut
# set up the project
cd ./Algonaut && uv sync
# activate the virtual environment
source ./.venv/bin/activate
```

> This project is developed on a Linux system. Though it _should_ work as well
> on Windows or MacOS, functionality on operating systems other than Linux
> hasn't been tested.
