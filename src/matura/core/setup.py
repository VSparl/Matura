"""Application settings and the process-wide logger.

Import `settings` for validated environment configuration and `logger` for the
configured logging instance.
"""

import logging
from pathlib import Path
from sys import stdout
from typing import ClassVar, Literal, override

from pydantic import SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Validated configuration loaded from environment variables and `.env`.

    Paths are expanded and resolved, negative limits are normalised and secret
    values are wrapped in Pydantic's `SecretStr`.
    """

    # Read `.env` from the working directory and ignore unrelated variables
    model_config: ClassVar[SettingsConfigDict] = SettingsConfigDict(env_file=".env", extra="ignore")

    # SecretStr keeps API keys out of logs and tracebacks
    LITELLM_API_KEY: SecretStr = SecretStr("litellm-placeholder")
    LITELLM_API_BASE: str = "http://127.0.0.1:4000"

    # Base directory for prompt template lookup
    SYSTEM_PROMPT_BASE: Path = Path(".", "src", "matura", "prompts")
    # Writable workspace exposed to file-system and coding tools
    SANDBOX_DIR: Path = Path("sandbox")
    # Request cap for one agent attempt; -1 disables the cap
    MAX_REQUESTS_PER_RUN: int | None = 50
    # Orchestration-turn cap; -1 disables the cap
    MAX_ORCHESTRATOR_CYCLES: int | None = 50

    # Analytics paths are created only when a recorder exports a run
    ANALYTICS_ENABLED: bool = True
    ANALYTICS_OUTPUT_DIR: Path = Path("analytics")
    ANALYTICS_CAPTURE_CONTENT: bool = False
    ANALYTICS_MAX_PAYLOAD_CHARS: int = 2000
    ANALYTICS_INCLUDE_EVENTS: bool = True

    # Logging options
    LOG_LEVEL: Literal["DEBUG", "INFO", "WARNING", "ERROR", "FATAL"] = "INFO"
    LOG_PATH: Path | None = None

    # Optional ntfy endpoint for workflow completion notifications
    NTFY_URL: str | None = None

    @field_validator("LOG_LEVEL", mode="before")
    @classmethod
    def make_case_insensitive(cls, value: str) -> str:
        """Normalise log levels to uppercase before validation."""
        return value.upper()

    @field_validator("MAX_REQUESTS_PER_RUN", "MAX_ORCHESTRATOR_CYCLES")
    @classmethod
    def none_if_negative(cls, value: int) -> int | None:
        """Convert the documented `-1` sentinel into no limit."""
        if value == -1:
            return None
        if value < -1:
            raise ValueError("only positive numbers are allowed, set to -1 to disable")
        return value

    @field_validator("ANALYTICS_MAX_PAYLOAD_CHARS")
    @classmethod
    def non_negative_payload_limit(cls, value: int) -> int:
        """Reject payload limits that would make analytics truncation invalid."""
        if value < 0:
            raise ValueError("analytics payload limit must be non-negative")
        return value

    @field_validator("SYSTEM_PROMPT_BASE", "SANDBOX_DIR", "LOG_PATH", "ANALYTICS_OUTPUT_DIR")
    @classmethod
    def resolve_path(cls, value: Path | None) -> Path | None:
        """Expand user-relative paths and resolve them before use."""
        if not value:
            return None
        return value.expanduser().resolve()


class ColoredFormatter(logging.Formatter):
    """Format log records with an ANSI colour for their severity."""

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
        """Return a coloured log line while preserving the configured format."""
        color: str = self.COLORS.get(record.levelno, self.RESET)
        log_text: str = super().format(record)
        return f"{color}{log_text}{self.RESET}"


# Validate settings once and share the result across the process
settings = Settings()

# Configure a stdout logger with optional file mirroring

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

# Console output is always enabled
console_logger = logging.StreamHandler(stdout)
console_logger.setFormatter(console_formatter)
logger.addHandler(console_logger)
logger.debug("Successfully set up console logger")

# File output is opt-in through `LOG_PATH`
if settings.LOG_PATH:
    # Start each process with a fresh log file
    file_logger = logging.FileHandler(settings.LOG_PATH, mode="w", encoding="utf-8")
    file_formatter = logging.Formatter(
        fmt=formatter_settings["fmt"],
        style="{",
        datefmt=formatter_settings["datefmt"],
    )
    file_logger.setFormatter(file_formatter)
    logger.addHandler(file_logger)
    logger.debug("Successfully set up file logger with path %s", settings.LOG_PATH)

# Log the effective configuration to aid debugging
logger.debug("Set system prompt directory to %s", settings.SYSTEM_PROMPT_BASE)
logger.info("Analytics are %s", "enabled" if settings.ANALYTICS_ENABLED else "disabled")
if settings.ANALYTICS_CAPTURE_CONTENT:
    logger.warning(
        "ANALYTICS_CAPTURE_CONTENT is set to True. "
        "This can lead to large file sizes and messages being stored in plaintext!"
    )
