from pydantic_ai import Agent
from pydantic_ai.models.openai import OpenAIChatModel
from pydantic_ai.providers.litellm import LiteLLMProvider
from utils.setup import logger, settings

# Point model to LiteLLM Proxy server using OpenAI API endpoint
# For now, this uses a hardcoded value for the LLM model
logger.info("Setting up model")
proxy_model = OpenAIChatModel(
    "gemma4:31b",
    provider=LiteLLMProvider(
        api_base=settings.LITELLM_API_BASE,
        api_key=settings.LITELLM_API_KEY.get_secret_value(),
    ),
)


class ExampleAgent(Agent):
    """The most basic possible agent. Uses `gemma4:31b` under the hood.

    system_prompt (str), optional: The system prompt
    """

    def __init__(self, system_prompt: str | None = None, *args, **kwargs):
        if system_prompt == None:
            system_prompt = "You are a helpful assistant."
        super().__init__(model=proxy_model, system_prompt=system_prompt)
