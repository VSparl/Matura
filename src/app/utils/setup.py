"""Setup file.

This module sets up the environment variables and logger.
Import `settings` for the env vars and `logger` for the logger.
"""

import logging
from sys import stdout
from typing import Literal

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """This class holds settings that can be configured through environment variables.

    It sources the `.env` file automatically and applies pydantic validation /
    conversion to the environment variables.
    """

    # Source environment variables from the env file in the cwd the script was
    # called from, ignoring extra defined variables.
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # Pydantic secret strings ensure that the string is censored if it is ever shown
    LITELLM_API_KEY: SecretStr = SecretStr("litellm-placeholder")
    LITELLM_API_BASE: str = "http://127.0.0.1:4000"

    # Logging options
    LOG_LEVEL: Literal["DEBUG", "INFO", "WARNING", "ERROR", "FATAL"] = "INFO"
    LOG_PATH: str = ""  # Empty for no file logging


# Instantiate & apply settings that will be imported by other modules
settings = Settings()

# === Logger setup ===

logger = logging.getLogger(__name__)
logger.setLevel(settings.LOG_LEVEL)
formatter = logging.Formatter(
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
