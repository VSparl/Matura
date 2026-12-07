"""Minimal CEO-to-research-lead workflow for a single question."""

from pathlib import Path

from pydantic_ai.capabilities import WebFetch, WebSearch

from matura.analytics import AnalyticsRecorder
from matura.core.algonaut import Algonaut, AlgonautSettings
from matura.core.orchestrator import Orchestrator
from matura.core.setup import logger
from matura.core.tasks import Task

analytics: AnalyticsRecorder = AnalyticsRecorder(workflow_name="minimal")

ceo: Algonaut = Algonaut(
    role="ceo",
    team="ceo",
    description="Company CEO. Highest-ranking employee.",
    settings=AlgonautSettings(
        model_names=["general-small", "general-medium"],
        system_prompt=Path("minimal", "ceo.md"),
    ),
    recorder=analytics,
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
    recorder=analytics,
)


# Run the workflow only when this module is executed directly
if __name__ == "__main__":
    logger.info(f"Running workflow {__file__}")
    orchestrator: Orchestrator = Orchestrator(recorder=analytics, workflow_name="minimal")
    root_task: str = (
        "What are the most recent developments in American politics, and how does it influence the coming two years?"
    )

    orchestrator.init(
        "ceo@ceo",
        f"Answer the following question using methods and tools at your disposal as a CEO:\n{root_task}",
    )

    try:
        result: Task = orchestrator.run()
        print(result.result)
    finally:
        if analytics.run_record is not None and analytics.export_path is None:
            _ = analytics.finish_and_export()
