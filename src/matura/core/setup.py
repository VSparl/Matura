"""Setup file.

This module sets up the environment variables and logger.
Import `settings` for the env vars and `logger` for the logger.
"""

import logging
from pathlib import Path
from sys import stdout
from typing import Literal, override

from pydantic import SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """This class holds settings that can be configured through environment variables.

    It sources the `.env` file automatically and applies pydantic validation /
    conversion to the environment variables.
    """

    # Source environment variables from the env file in the project root,
    # ignoring extra defined variables.
    model_config: SettingsConfigDict = SettingsConfigDict(env_file=".env", extra="ignore")  # pyright: ignore[reportIncompatibleVariableOverride]

    # Pydantic secret strings ensure that the string is censored if it is ever shown
    LITELLM_API_KEY: SecretStr = SecretStr("litellm-placeholder")
    LITELLM_API_BASE: str = "http://127.0.0.1:4000"

    # Base directory in which to look for system prompts
    SYSTEM_PROMPT_BASE: Path = Path(".")

    # Logging options
    LOG_LEVEL: Literal["DEBUG", "INFO", "WARNING", "ERROR", "FATAL"] = "INFO"
    LOG_PATH: str = ""  # Empty for no file logging

    @field_validator("LOG_LEVEL", mode="before")
    @classmethod
    def make_case_insensitive(cls, value: str) -> str:
        return value.upper()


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

logger = logging.getLogger(__name__)
logger.setLevel(settings.LOG_LEVEL)
formatter = ColoredFormatter(
    "{asctime}.{msecs:.0f} | {levelname}: {message}",
    style="{",
    datefmt="%Y-%m-%d %H:%M:%S",
)

# Logging to stdout
console_logger = logging.StreamHandler(stdout)
console_logger.setFormatter(formatter)
logger.addHandler(console_logger)
logger.debug("Successfully set up console logger")

# Logging to file
if settings.LOG_PATH:
    # Overwrite old logs on startup
    file_logger = logging.FileHandler(settings.LOG_PATH, mode="w", encoding="utf-8")
    file_logger.setFormatter(formatter)
    logger.addHandler(file_logger)
    logger.debug("Successfully set up file logger with path %s", settings.LOG_PATH)
