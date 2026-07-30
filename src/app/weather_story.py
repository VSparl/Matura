from dataclasses import dataclass
from random import uniform

from pydantic_ai import Agent, RunContext
from utils.agent import proxy_model
from utils.setup import logger

logger.info("Creating shared context class")


# Both agents can read from this dataclass as it's passed to both as shared context
@dataclass
class PrecisionInformation:
    decimals: int = 3


# Weather agent with access to the shared context dataclass
logger.info("Defining weather agent")
weather_agent = Agent(
    model=proxy_model,
    deps_type=PrecisionInformation,
    system_prompt="You report weather based on the user's location preference.",
)

logger.info("\tDefining weather agent's weather search tool")


# Deterministic tool to get weather information that outputs the precise values
# to the terminal so that the values in the final result can be checked against
# the tool call output
@weather_agent.tool
async def get_weather(ctx: RunContext[PrecisionInformation], location: str) -> str:
    """Get precise weather measurements for the provided location"""
    logger.info('"Get weather" tool called')
    temperature: float = round(uniform(-15.0, 40.0), ctx.deps.decimals)
    cloud_coverage: float = round(uniform(0.0, 100.0), ctx.deps.decimals)
    wind_speed: float = round(uniform(0.0, 60.0), ctx.deps.decimals)

    answer: str = f"""
location: {location}
temperature: {temperature} °C
cloud coverage: {cloud_coverage}%
wind speed: {wind_speed} km/h WNW
    """

    logger.debug(f"Supplied answer by weather tool:\n{answer}")

    return "Here is the precise weather information\n\n" + answer


# Storyteller agent that should call the weather agent
logger.info("Defining story agent")
storyteller_agent = Agent(
    model=proxy_model,
    deps_type=PrecisionInformation,
    system_prompt="You write stories. If you need the weather, ask the weather agent.",
)

logger.info('\tDefining story agent "ask weather agent" tool')


# Delegation tool that calls the weather agent, which should then call the
# deterministic weather tool
@storyteller_agent.tool
async def ask_weather_agent(
    ctx: RunContext[PrecisionInformation], question: str
) -> str:
    """Ask the specialized weather agent for details."""

    logger.info('"Ask weather agent" tool called')

    result = await weather_agent.run(
        question,
        deps=ctx.deps,  # Share state with called agent
        usage=ctx.usage,  # Pool token usage together
    )

    return result.output


logger.info("Querying server...")
result = storyteller_agent.run_sync(
    user_prompt="Write a story set in Tokyo that takes into account the current"
    "weather there. It should feature weather measurements in the HIGHEST"
    "precision you have access to. Don't shorten the decimal places, even if they"
    "would be too many to be relevant to the story.",
    deps=PrecisionInformation(decimals=5),
)
print(f"\n\nRESULT:\n\n{result.output}")

logger.info(f"usage: {result.usage}")
