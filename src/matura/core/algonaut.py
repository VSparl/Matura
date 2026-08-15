"""Define `Algonaut` agents and everything related to it.

Here, the `Algonaut` class is defined, which adds custom implementations on top
of Pydantic AI's existing `Agent` class.
"""

import os
from typing import Generic, TypeVar

from pydantic import BaseModel, ConfigDict, Field
from pydantic_ai import Agent, AgentRunResult, ModelMessage, ModelSettings
from pydantic_ai.exceptions import UnexpectedModelBehavior
from pydantic_ai.models.openai import OpenAIChatModel
from pydantic_ai.providers.litellm import LiteLLMProvider

from matura.core.setup import logger, settings

# Declare TypeVars matching Pydantic AI's Agent parameters
Deps = TypeVar("Deps")
ResultData = TypeVar("ResultData")


def get_system_prompt(content: str) -> str:
    """Look for the system prompt either as a string or as a path to a markdown file.

    If the content provided ends in `.md`, return the contents of the file.
    If the file can't be accessed or read, it uses a fallback system prompt.
    It is recommended to use a filepath instead of a raw string for the system prompt.
    """
    # Set default system prompt
    system_prompt: str = "You are a helpful assistant."

    # Check if it's a markdown file
    if len(content) >= 3 and content[-3:].lower() == ".md":
        # Look for system prompt markdown file
        if os.path.exists(content):
            logger.debug("Found system prompt file at %s", content)
            try:
                with open(content, "r", encoding="utf-8") as f:
                    system_prompt = f.read()
            except PermissionError:
                logger.error(
                    "Permission error opening file %s. Reverting to default system prompt.",
                    content,
                )
        else:
            logger.error(
                "Couldn't find system prompt file at %s, reverting to default system prompt.",
                content,
            )

    else:  # It's not a markdown file -> treat it as plain input
        logger.warning(
            "System prompt wasn't specified as a path to a markdown file. "
            "Consider using file paths instead of strings directly."
        )
        system_prompt = content

    return system_prompt


class AlgonautSettings(BaseModel):
    """The settings to define an Algonaut instance.

    Algonauts are the core unit of the system, using a tiered system of multiple models
    for tool use.
    """

    # Allow arbitrary types so Pydantic doesn't check the stuff inside `ModelSettings`
    model_config = ConfigDict(arbitrary_types_allowed=True)

    # Models (from weak to strong) as LiteLLM names them
    model_names: list[str] = Field(min_length=1)
    # Path to system prompt or system prompt itself as string
    system_prompt: str

    # Pass any required settings on to the `Agent` instance
    agent_settings: ModelSettings = ModelSettings()


class Algonaut(Generic[Deps, ResultData]):
    """The Algonaut, the core agent of the system.

    This class initialises Pydantic AI's `Agent` class and keeps track of things
    like which model to use, or history management.
    """

    # Cache models and provider at class level so they don't recreate connections
    _models: dict[str, OpenAIChatModel] = {}
    _provider: LiteLLMProvider | None = None

    def __init__(self, algonaut_settigns: AlgonautSettings, *args, **kwargs) -> None:
        self.settings = algonaut_settigns
        self.system_prompt = get_system_prompt(self.settings.system_prompt)

        self.agent: Agent[Deps, ResultData] = Agent(
            *args,
            **kwargs,
            system_prompt=self.system_prompt,
            model_settings=self.settings.agent_settings,
        )
        self.history: list[ModelMessage] = []
        self.model_index: int = 0

    @classmethod
    def get_chat_model(cls, model_name: str) -> OpenAIChatModel:
        """Get the OpenAIChatModel associated with the model name string"""
        if model_name not in cls._models:
            logger.debug("Initialising chat model [%s]", model_name)
            cls._models[model_name] = OpenAIChatModel(
                model_name=model_name,
                provider=cls._get_provider(),
            )

        return cls._models[model_name]

    @classmethod
    def _get_provider(cls) -> LiteLLMProvider:
        """Lazily load provider so Pydantic has time to resolve env vars"""
        if cls._provider is None:
            cls._provider = LiteLLMProvider(
                api_base=settings.LITELLM_API_BASE,
                api_key=settings.LITELLM_API_KEY.get_secret_value(),
            )
        return cls._provider

    @property
    def current_model_string(self) -> str:
        """Name of the model that should be used for the current task."""
        return self.settings.model_names[self.model_index]

    def run_sync(
        self,
        prompt: str,
        reset_after_escalation: bool = False,
        *args,
        **kwargs,
    ) -> AgentRunResult[ResultData] | None:
        """Run the prompt, escalating to more advanced models if necessary.

        reset_after_escalation: bool (default=False) - Whether the model tier should be
            reset to the lowest tier after a successful response
        """
        # Inject message history, but make it overwriteable
        kwargs.setdefault("message_history", self.history)

        for i in range(self.model_index, len(self.settings.model_names)):
            # If we've reached another loop, bump the model skill level
            self.model_index = i

            try:
                logger.debug("Sending request to model [%s]", self.current_model_string)
                result = self.agent.run_sync(
                    *args,
                    **kwargs,
                    user_prompt=prompt,
                    model=self.get_chat_model(self.current_model_string),
                )
                # `all_messages` includes mock tool call responses from structured output
                self.history = result.all_messages()
                if reset_after_escalation:
                    # Reset model complexity because the request succeeded
                    self.model_index = 0
                return result

            except UnexpectedModelBehavior:
                logger.warning("Model [%s] failed. Escalating...", self.current_model_string)
                if i == len(self.settings.model_names) - 1:
                    # Exhausted all options
                    logger.error("All models failed!")
                    raise  # Re-raise the error, we can't do anything about it now
