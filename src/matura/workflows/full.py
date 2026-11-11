from pathlib import Path

from pydantic_ai import RunUsage
from pydantic_ai.capabilities.web_fetch import WebFetch
from pydantic_ai.capabilities.web_search import WebSearch
from pydantic_ai_harness import Coder, FileSystem

from matura.core.algonaut import Algonaut, AlgonautSettings, Registry
from matura.core.orchestrator import Orchestrator
from matura.core.setup import logger
from matura.core.tasks import Task

SANDBOX_DIR: Path = Path(".", "sandbox")
AGENT_PROMPT_ARGS: dict[str, str] = {"working_dir": str(SANDBOX_DIR.resolve())}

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
        FileSystem(root_dir=SANDBOX_DIR, read_only=True, protected_patterns=[]),
    ],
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
        model_names=["general-small", "coding-medium", "coding-large"],
        system_prompt=Path("full", "dev", "lead.md"),
        jinja_args=AGENT_PROMPT_ARGS,
    ),
    capabilities=[
        FileSystem(root_dir=SANDBOX_DIR, read_only=True, protected_patterns=[]),
    ],
)

coder: Algonaut = Algonaut(
    role="coder",
    team=DEV_TEAM,
    description="Writes code.",
    settings=AlgonautSettings(
        model_names=["coding-small", "coding-medium", "coding-large"],
        system_prompt=Path("full", "dev", "coder.md"),
        jinja_args=AGENT_PROMPT_ARGS,
    ),
    capabilities=[
        # FileSystem(root_dir=SANDBOX_DIR, read_only=False, protected_patterns=[]),
        Coder(workspace=SANDBOX_DIR, subagents=[])
    ],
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
        FileSystem(root_dir=SANDBOX_DIR, read_only=False, protected_patterns=[]),
    ],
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
        WebSearch(native=False, local=True),  # Native search not supported by LiteLLM -> use DDG
        WebFetch(native=False, local=True),
    ],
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
)

# Setup
SANDBOX_DIR.mkdir(exist_ok=True)
orchestrator: Orchestrator = Orchestrator()

if __name__ == "__main__":
    if input("Run full task? [Y/n] ").lower() != "n":
        orchestrator.init(
            "ceo@ceo",
            "A client needs a 'Unified Weather & Air Quality' API. They don't want to manage multiple API keys for different providers. We need to build a proxy service that aggregates data from at least two different weather APIs, normalizes the output into a single custom JSON format, and caches results for 15 minutes to save costs.",
        )
        result: Task = orchestrator.run()
        print(f"{result.assignee_id} has completed the root task:\n\n{result.result}")

    sum: RunUsage = RunUsage()
    for a in Registry.registry:
        sum += a.usage
    logger.info("Final usage: %s", sum)
