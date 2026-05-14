from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv


ROOT_DIR = Path(__file__).resolve().parent
DATA_DIR = ROOT_DIR / "data"
DEFAULT_DB_PATH = DATA_DIR / "sql_skill.db"


@dataclass(frozen=True)
class AIConfig:
    provider: str
    api_base_url: str
    api_key: str
    api_model: str
    local_base_url: str
    local_api_key: str
    local_model: str


def load_ai_config() -> AIConfig:
    load_dotenv(ROOT_DIR / ".env")

    return AIConfig(
        provider=os.getenv("AI_PROVIDER", "rule"),
        api_base_url=os.getenv("API_BASE_URL", "https://api.openai.com/v1"),
        api_key=os.getenv("API_KEY", ""),
        api_model=os.getenv("API_MODEL", "gpt-4.1-mini"),
        local_base_url=os.getenv("LOCAL_BASE_URL", "http://localhost:1234/v1"),
        local_api_key=os.getenv("LOCAL_API_KEY", "lm-studio"),
        local_model=os.getenv("LOCAL_MODEL", "local-model-name"),
    )

