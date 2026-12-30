from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    lm_studio_base_url: str = "http://localhost:1234/v1"
    lm_studio_model: str = "qwen3-vl-8b-instruct"
    lm_studio_api_key: str = "lm-studio"
    llm_request_timeout: float = 600.0
    agent_max_page_chars: int = 12_000
    browser_timeout_ms: int = 20_000


@lru_cache
def get_settings() -> Settings:
    return Settings()
