"""Setup file.

This module sets up the environment variables and logger.
Import `settings` for the env vars and `logger` for the logger.
"""

import logging
from pathlib import Path
from sys import stdout
from typing import ClassVar, Literal, override

from pydantic import SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """This class holds settings that can be configured through environment variables.

    It sources the `.env` file automatically and applies pydantic validation /
    conversion to the environment variables.
    """

    # Source environment variables from the env file in the project root,
    # ignoring extra defined variables.
    model_config: ClassVar[SettingsConfigDict] = SettingsConfigDict(env_file=".env", extra="ignore")

    # Pydantic secret strings ensure that the string is censored if it is ever shown
    LITELLM_API_KEY: SecretStr = SecretStr("litellm-placeholder")
    LITELLM_API_BASE: str = "http://127.0.0.1:4000"

    # Base directory in which to look for system prompts
    SYSTEM_PROMPT_BASE: Path = Path(".", "src", "matura", "prompts")
    # Workspace exposed to file-system and coding tools
    SANDBOX_DIR: Path = Path("sandbox")
    # How many requests an agent can make in a turn
    MAX_REQUESTS_PER_RUN: int | None = 50
    # How many cycles the orchestrator performs
    MAX_ORCHESTRATOR_CYCLES: int | None = 50

    # Analytics options. The output directory is only created when a
    # recorder is explicitly exported; importing the package never touches disk.
    ANALYTICS_ENABLED: bool = True
    ANALYTICS_OUTPUT_DIR: Path = Path("analytics")
    ANALYTICS_CAPTURE_CONTENT: bool = False
    ANALYTICS_MAX_PAYLOAD_CHARS: int = 2000
    ANALYTICS_INCLUDE_EVENTS: bool = True

    # Logging options
    LOG_LEVEL: Literal["DEBUG", "INFO", "WARNING", "ERROR", "FATAL"] = "INFO"
    LOG_PATH: Path | None = None

    # NTFY url for sending notifications when agents finish
    NTFY_URL: str | None = None

    @field_validator("LOG_LEVEL", mode="before")
    @classmethod
    def make_case_insensitive(cls, value: str) -> str:
        return value.upper()

    @field_validator("MAX_REQUESTS_PER_RUN", "MAX_ORCHESTRATOR_CYCLES")
    @classmethod
    def none_if_negative(cls, value: int) -> int | None:
        if value == -1:
            return None
        if value < -1:
            raise ValueError("only positive numbers are allowed, set to -1 to disable")
        return value

    @field_validator("ANALYTICS_MAX_PAYLOAD_CHARS")
    @classmethod
    def non_negative_payload_limit(cls, value: int) -> int:
        if value < 0:
            raise ValueError("analytics payload limit must be non-negative")
        return value

    @field_validator("SYSTEM_PROMPT_BASE", "SANDBOX_DIR", "LOG_PATH", "ANALYTICS_OUTPUT_DIR")
    @classmethod
    def resolve_path(cls, value: Path | None) -> Path | None:
        if not value:
            return None
        return value.expanduser().resolve()


class ColoredFormatter(logging.Formatter):
    """Custom formatter to colour the logging severity marker."""

    COLORS: dict[int, str] = {
        logging.DEBUG: "\033[34m",  # Blue
        logging.INFO: "\033[32m",  # Green
        logging.WARNING: "\033[33m",  # Yellow
        logging.ERROR: "\033[31m",  # Red
        logging.CRITICAL: "\033[1;31m",  # Bold Red
    }
    RESET: str = "\033[0m"

    @override
    def format(self, record: logging.LogRecord) -> str:
        color: str = self.COLORS.get(record.levelno, self.RESET)
        log_text: str = super().format(record)
        return f"{color}{log_text}{self.RESET}"


# Instantiate & apply settings that will be imported by other modules
settings = Settings()

# === Logger setup ===

formatter_settings: dict[str, str] = {
    "fmt": "{asctime}.{msecs:.0f} | {levelname}: {message}",
    "style": "{",
    "datefmt": "%Y-%m-%d %H:%M:%S",
}

logger = logging.getLogger(__name__)
logger.setLevel(settings.LOG_LEVEL)
console_formatter = ColoredFormatter(
    fmt=formatter_settings["fmt"],
    style="{",
    datefmt=formatter_settings["datefmt"],
)

# Logging to stdout
console_logger = logging.StreamHandler(stdout)
console_logger.setFormatter(console_formatter)
logger.addHandler(console_logger)
logger.debug("Successfully set up console logger")

# Logging to file
if settings.LOG_PATH:
    # Overwrite old logs on startup
    file_logger = logging.FileHandler(settings.LOG_PATH, mode="w", encoding="utf-8")
    file_formatter = logging.Formatter(
        fmt=formatter_settings["fmt"],
        style="{",
        datefmt=formatter_settings["datefmt"],
    )
    file_logger.setFormatter(file_formatter)
    logger.addHandler(file_logger)
    logger.debug("Successfully set up file logger with path %s", settings.LOG_PATH)

# === Setup information ===
logger.debug("Set system prompt directory to %s", settings.SYSTEM_PROMPT_BASE)
logger.info("Analytics are %s", "enabled" if settings.ANALYTICS_ENABLED else "disabled")
if settings.ANALYTICS_CAPTURE_CONTENT:
    logger.warning(
        "ANALYTICS_CAPTURE_CONTENT is set to True. "
        "This can lead to large file sizes and messages being stored in plaintext!"
    )
