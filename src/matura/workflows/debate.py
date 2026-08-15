from pydantic import BaseModel, Field
from pydantic_ai import RunUsage

from src.matura.core.algonaut import Algonaut, AlgonautSettings
from src.matura.core.setup import logger

# ====================
# Run configuration
# ====================
DEBATE_TOPIC: str = "Should school start later so children can sleep in?"
DEBATE_MAX_ROUNDS: int = 3


class DebateAnswer(BaseModel):
    """Structured output model for Agent responses.

    Contains an `argument` field with the markdown-formatted argument for the turn.
    The `conclude` flag determines whether the agent is ready to conclude the debate.
    """

    argument: str = Field(description="Your argument. You may use markdown syntax inside this field.")
    conclude: bool = Field(
        description="Set to `True` once you are ready to conclude the debate. Do this when "
        "you believe you have all the necessary facts.",
        default=False,
    )


# ====================
# Agent definitions
# ====================
pro_agent: Algonaut[None, DebateAnswer] = Algonaut(
    AlgonautSettings(
        model_names=["gemma4:31b"],
        system_prompt="./src/matura/prompts/debate/pro.md",
    ),
    output_type=DebateAnswer,
)

contra_agent: Algonaut[None, DebateAnswer] = Algonaut(
    AlgonautSettings(
        model_names=["gemma4:31b"],
        system_prompt="./src/matura/prompts/debate/contra.md",
    ),
    output_type=DebateAnswer,
)

summariser_agent: Algonaut[None, str] = Algonaut(
    AlgonautSettings(
        model_names=["gemma4:31b"],
        system_prompt="./src/matura/prompts/debate/summarise.md",
    ),
)


# ====================
# Debate start
# ====================
prompt: str = f'The topic of debate is: "{DEBATE_TOPIC}". Prepare your opening statement.'
transcript: list[str] = []
usage = RunUsage()  # Pool usage for the whole debate
for i in range(DEBATE_MAX_ROUNDS):
    logger.info("Entering round %s / %s", i + 1, DEBATE_MAX_ROUNDS)
    # PRO
    pro_opinion = pro_agent.run_sync(prompt, True, usage=usage)
    if not pro_opinion:
        logger.error("PRO agent sent back an empty response in run %s", i)
        continue
    logger.debug("Received response from PRO side")
    transcript.append(f"PRO argued:\n{pro_opinion.output.argument}\n\n---")

    # CONTRA
    prompt = f"PRO argued:\n{pro_opinion.output.argument}\n\nRespond."
    contra_opinion = contra_agent.run_sync(prompt, True, usage=usage)
    if not contra_opinion:
        logger.error("CONTRA agent sent back an empty response in run %s", i)
        continue
    logger.debug("Received response from CONTRA side")
    transcript.append(f"CONTRA argued:\n{contra_opinion.output.argument}\n\n---")
    prompt = f"CONTRA argued:\n{contra_opinion.output.argument}\n\nRespond."

    # Conclusion check
    if pro_opinion.output.conclude and contra_opinion.output.conclude:
        logger.info("Agents have agreed to conclude the debate after run %s", i + 1)
        break

else:
    logger.info("Max rounds (%s) reached, proceeding to summary", DEBATE_MAX_ROUNDS)


# ====================
# Summarisation
# ====================
response = summariser_agent.run_sync("\n".join(transcript), usage=usage)
if not response:
    logger.fatal("Summary Agent sent back an empty response")
    exit(1)
print(f"\n\n{'=' * 20}\nResult\n{'=' * 20}\n{response.output}")
logger.info("Usage: %s", response.usage)
