from matura.core.algonaut import Algonaut, AlgonautSettings
from matura.core.orchestrator import Orchestrator
from matura.core.tasks import Task

orchestrator: Orchestrator = Orchestrator()

ceo: Algonaut = Algonaut(
    role="ceo",
    team="ceo",
    description="Company CEO. Highest-ranking employee.",
    settings=AlgonautSettings(
        model_names=["gemma4:31b"],
        system_prompt="You are the CEO of the company.",
    ),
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
        model_names=["gemma4:31b"],
        system_prompt="You are the team lead for the development team. Coordinate with other teams and assign tasks.",
    ),
)

coder: Algonaut = Algonaut(
    role="coder",
    team=DEV_TEAM,
    description="Writes code.",
    settings=AlgonautSettings(
        model_names=["gemma4:31b"],
        system_prompt="You write code for the company. Write clean, documented code. Submit for review to employee with ID `reviewer@dev`.",
    ),
)

reviewer: Algonaut = Algonaut(
    role="reveiwer",
    team=DEV_TEAM,
    description="Reviews code.",
    settings=AlgonautSettings(
        model_names=["gemma4:31b"],
        system_prompt="You review code written by the coder (ID `coder@dev`).",
    ),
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
        model_names=["gemma4:31b"],
        system_prompt="You are the team lead for the market research team. Coordinate with other teams and assign tasks.",
    ),
)

analyst: Algonaut = Algonaut(
    role="analyst",
    team=RESEARCH_TEAM,
    description="Analyst that reviews and summarises data.",
    settings=AlgonautSettings(
        model_names=["gemma4:31b"],
        system_prompt="You process data. Do exactly what is asked of you and be precise.",
    ),
)

researcher: Algonaut = Algonaut(
    role="researcher",
    team=RESEARCH_TEAM,
    description="Researcher that finds information.",
    settings=AlgonautSettings(
        model_names=["gemma4:31b"],
        system_prompt="Your job is to research the topic given to you. Be precise.",
    ),
)

if __name__ == "__main__":
    orchestrator.init(
        "ceo@ceo",
        "This is a freshly made company you're running. Get to know your employees and company structure. Send Mails and assign tasks for the employees to get to know each other as well and exchange mails.",
    )
    result: Task = orchestrator.run()
    print(result.result)
