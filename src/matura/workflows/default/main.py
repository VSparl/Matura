"""End-to-end FinSim company workflow with three-level delegation."""

from pathlib import Path

from pydantic_ai import RunUsage, ToolCallPart
from pydantic_ai.capabilities.web_fetch import WebFetch
from pydantic_ai.capabilities.web_search import WebSearch
from pydantic_ai_harness import (
    ClearToolResults,
    Coder,
    DeduplicateFileReads,
    FileSystem,
    SummarizingCompaction,
    TieredCompaction,
)

from matura.analytics import AnalyticsRecorder
from matura.core.algonaut import Algonaut, AlgonautSettings, Registry
from matura.core.orchestrator import Orchestrator
from matura.core.setup import logger, settings
from matura.core.tasks import Task

WORKFLOW_NAME: str = "FinSim"
BRIEF_FILENAME: str = "brief_finsim.md"

AGENT_PROMPT_ARGS: dict[str, str] = {"working_dir": str(settings.SANDBOX_DIR)}

# Share one recorder across every agent and the orchestrator
analytics: AnalyticsRecorder = AnalyticsRecorder(workflow_name=WORKFLOW_NAME)


def file_key_id(call: ToolCallPart) -> str | None:
    """Function to identify and differentiate file read tool calls, required by the `DeduplicateFileReads()` capability.

    Source: https://pydantic.dev/docs/ai/harness/compaction/#the-recommended-default-tieredcompaction
    """
    if call.tool_name != "read_file":
        return None
    return call.args_as_dict().get("path")


# Compact old context in stages before it can exhaust the model window
compaction_system = {
    "tiers": [
        DeduplicateFileReads(file_key=file_key_id),
        ClearToolResults(keep_pairs=4, max_fraction=0.7),
        SummarizingCompaction(keep_messages=15, max_fraction=0.7),
    ],
    "target_fraction": 0.7,
}

# The CEO delegates strategy work and only reviews the finished product
ceo: Algonaut = Algonaut(
    role="ceo",
    team="ceo",
    description="Company CEO. Highest-ranking employee.",
    settings=AlgonautSettings(
        model_names=["general-medium", "general-large"],
        system_prompt=Path("full", "ceo.md"),
        jinja_args=AGENT_PROMPT_ARGS,
    ),
    capabilities=[
        TieredCompaction(**compaction_system),
        FileSystem(root_dir=settings.SANDBOX_DIR, read_only=True, protected_patterns=[]),
    ],
    recorder=analytics,
)

# ================
# DEVELOPMENT TEAM
# ================
DEV_TEAM: str = "dev"
dev_lead: Algonaut = Algonaut(
    role="lead",
    team=DEV_TEAM,
    description="Team lead for development team.",
    settings=AlgonautSettings(
        model_names=["general-small", "coding-medium"],
        system_prompt=Path("full", "dev", "lead.md"),
        jinja_args=AGENT_PROMPT_ARGS,
    ),
    capabilities=[
        TieredCompaction(**compaction_system),
        FileSystem(root_dir=settings.SANDBOX_DIR, read_only=True, protected_patterns=[]),
    ],
    recorder=analytics,
)

coder: Algonaut = Algonaut(
    role="coder",
    team=DEV_TEAM,
    description="Writes code.",
    settings=AlgonautSettings(
        model_names=["coding-small", "coding-medium"],
        system_prompt=Path("full", "dev", "coder.md"),
        jinja_args=AGENT_PROMPT_ARGS,
    ),
    capabilities=[Coder(workspace=settings.SANDBOX_DIR, subagents=[])],
    recorder=analytics,
)

reviewer: Algonaut = Algonaut(
    role="reviewer",
    team=DEV_TEAM,
    description="Reviews code.",
    settings=AlgonautSettings(
        model_names=["coding-small", "coding-medium"],
        system_prompt=Path("full", "dev", "reviewer.md"),
        jinja_args=AGENT_PROMPT_ARGS,
    ),
    capabilities=[
        TieredCompaction(**compaction_system),
        FileSystem(root_dir=settings.SANDBOX_DIR, read_only=False, protected_patterns=[]),
    ],
    recorder=analytics,
)

designer: Algonaut = Algonaut(
    role="designer",
    team=DEV_TEAM,
    description="UX designer",
    settings=AlgonautSettings(
        model_names=["coding-medium"],
        system_prompt=Path("full", "dev", "ux.md"),
        jinja_args=AGENT_PROMPT_ARGS,
    ),
    capabilities=[Coder(workspace=settings.SANDBOX_DIR, subagents=[])],
    recorder=analytics,
)

# ====================
# MARKET RESEARCH TEAM
# ====================
RESEARCH_TEAM: str = "research"
research_lead: Algonaut = Algonaut(
    role="lead",
    team=RESEARCH_TEAM,
    description="Lead of the market research team.",
    settings=AlgonautSettings(
        model_names=["general-medium", "general-large"],
        system_prompt=Path("full", "research", "lead.md"),
        jinja_args=AGENT_PROMPT_ARGS,
    ),
    capabilities=[
        TieredCompaction(**compaction_system),
        FileSystem(root_dir=settings.SANDBOX_DIR, read_only=True, protected_patterns=[]),
    ],
    recorder=analytics,
)

analyst: Algonaut = Algonaut(
    role="analyst",
    team=RESEARCH_TEAM,
    description="Analyst that reviews and summarises data.",
    settings=AlgonautSettings(
        model_names=["general-medium", "general-large"],
        system_prompt=Path("full", "research", "analyst.md"),
        jinja_args=AGENT_PROMPT_ARGS,
    ),
    capabilities=[
        TieredCompaction(**compaction_system),
        FileSystem(root_dir=settings.SANDBOX_DIR, read_only=False, protected_patterns=[]),
    ],
    recorder=analytics,
)

researcher: Algonaut = Algonaut(
    role="researcher",
    team=RESEARCH_TEAM,
    description="Researcher that finds information.",
    settings=AlgonautSettings(
        model_names=["general-small", "general-medium"],
        system_prompt=Path("full", "research", "researcher.md"),
        jinja_args=AGENT_PROMPT_ARGS,
    ),
    capabilities=[
        TieredCompaction(**compaction_system),
        WebSearch(native=False, local=True),  # Native search not supported by LiteLLM -> use DDG
        WebFetch(native=False, local=True),
        FileSystem(root_dir=settings.SANDBOX_DIR, read_only=False, protected_patterns=[]),
    ],
    recorder=analytics,
)


def notify_finish(success: bool) -> None:
    """Send a mobile notification once the orchestration run is finished"""
    if not settings.NTFY_URL:
        logger.warning("No ntfy URL is specified in the .env file")
        return
    import subprocess

    _ = subprocess.run(
        [
            "curl",
            "-H",
            "Title: Algonaut run " + ("finished" if success else "FAILED"),
            "-H",
            "Priority: high",
            "-d",
            "Agent run " + ("encountered no errors." if success else "exited with errors!"),
            settings.NTFY_URL,
        ]
    )


# Prepare the writable sandbox before constructing agents
settings.SANDBOX_DIR.mkdir(parents=True, exist_ok=True)
task: str = Path(Path(__file__).resolve().parent, BRIEF_FILENAME).expanduser().resolve().read_text()
orchestrator: Orchestrator = Orchestrator(recorder=analytics, workflow_name=WORKFLOW_NAME)

# Run the workflow only when this module is executed directly
if __name__ == "__main__":
    logger.info(f"Running workflow {WORKFLOW_NAME}")
    try:
        orchestrator.init("ceo@ceo", task)
        result: Task = orchestrator.run()
        print(f"{result.assignee_id} has completed the root task:\n\n{result.result}")
        notify_finish(True)
    except Exception as e:
        logger.critical(e)
        notify_finish(False)
    finally:
        # Export setup failures that happen before `run()` starts
        if analytics.run_record is not None and analytics.export_path is None:
            _ = analytics.finish_and_export()

    sum: RunUsage = RunUsage()
    for a in Registry.registry:
        sum += a.usage
    logger.info("Final usage: %s", sum)
