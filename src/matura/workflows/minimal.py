from pathlib import Path

from pydantic_ai.capabilities import WebFetch, WebSearch

from matura.core.algonaut import Algonaut, AlgonautSettings
from matura.core.orchestrator import Orchestrator
from matura.core.tasks import Task

ceo: Algonaut = Algonaut(
    role="ceo",
    team="ceo",
    description="Company CEO. Highest-ranking employee.",
    settings=AlgonautSettings(
        model_names=["general-small", "general-medium"],
        system_prompt=Path("minimal", "ceo.md"),
    ),
)

research_lead: Algonaut = Algonaut(
    role="lead",
    team="research",
    description="Lead of the market research team.",
    settings=AlgonautSettings(
        model_names=["general-medium", "general-large"],
        system_prompt=Path("minimal", "research.md"),
    ),
    capabilities=[
        WebSearch(native=False, local=True),  # Native search not supported by LiteLLM -> use DDG
        WebFetch(native=False, local=True),
    ],
)


if __name__ == "__main__":
    orchestrator: Orchestrator = Orchestrator()
    root_task: str = (
        input("Enter root task for CEO, leave empty for default: ")
        or "What are the most recent developments in American politics, and how does it influence the coming two years?"
    )
    orchestrator.init(
        "ceo@ceo", f"Answer the following question using methods and tools at your disposal as a CEO:\n{root_task}"
    )

    result: Task = orchestrator.run()
    print(result.result)
