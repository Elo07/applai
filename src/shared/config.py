"""
src/shared/config.py
"""
from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict


def _find_env_file() -> str:
    current = Path.cwd()
    for directory in [current, *current.parents]:
        candidate = directory / ".env"
        if candidate.exists():
            return str(candidate)
    return ".env"


_env_path = _find_env_file()


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=_env_path,
        env_file_encoding="utf-8",
        extra="ignore",
    )

    openrouter_api_key: str
    openrouter_model: str = "google/gemini-3-flash-preview"
    openrouter_base_url: str = "https://openrouter.ai/api/v1"
    tavily_api_key: str
    log_level: str = "info"
    max_search_calls: int = 5
    max_agent_steps: int = 10


settings = Settings()  # type: ignore[call-arg]