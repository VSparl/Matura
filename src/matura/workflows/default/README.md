# Default Workflow

This directory serves as a generic starting point, with the agents being
supplied with the content in the brief file and nothing else. Change
`BRIEF_FILENAME` in `main.py` to select which file is used as the brief.

Before running:

- Set `LITELLM_API_BASE` and `LITELLM_API_KEY` for a reachable proxy
- Point `SYSTEM_PROMPT_BASE` at `src/matura/prompts`
- Make sure `SANDBOX_DIR` is writable
- Check that every model alias in `main.py` exists in the proxy configuration

Run it from the repository root with:

```bash
uv run python -m matura.workflows.default.main
```

The workflow starts with `CEO` reviewing the brief and delegating work to the
development and research leads. It exports analytics automatically when the
orchestrator exits. Several example briefs are included in this directory.
