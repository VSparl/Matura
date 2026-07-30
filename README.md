# Matura Project &mdash; Victor Sparleanu

> [!NOTE]
> Development for this project happens on
> [Codeberg](https://codeberg.org/VSparl/Matura) with a mirror on
> [GitHub](https://github.com/VSparl/Matura) strictly for visibility.

This repository contains the source code for my Matura project in informatics at
Kantonsschule Zug.

## Setup

You can install the required python version and dependencies using `uv`:

```bash
# clone the repository
git clone https://codeberg.org/VSparl/Matura.git ./Agentic-AI-Team
# set up the project
cd ./Agentic-AI-Team && uv sync
# activate the virtual environment
source ./.venv/bin/activate
```

> This project is developed on a Linux system. Though it _should_ work as well
> on Windows or MacOS, functionality on operating systems other than Linux
> hasn't been tested.

## Dependencies

- Pydantic: data validation
- LiteLLM: allows switching out where the inference is hosted
