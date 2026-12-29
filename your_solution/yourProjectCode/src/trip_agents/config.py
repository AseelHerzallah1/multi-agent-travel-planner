from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

PACKAGE_DIR = Path(__file__).resolve().parent
PROJECT_CODE_DIR = PACKAGE_DIR.parents[1]
REPO_ROOT = PROJECT_CODE_DIR.parents[1]
INSTRUCTIONS_DIR = REPO_ROOT / "instructions_and_data"
DATA_DIR = INSTRUCTIONS_DIR / "data"
SCENARIOS_DIR = INSTRUCTIONS_DIR / "scenarios"
OUTPUTS_DIR = REPO_ROOT / "your_solution" / "outputs"
STAGE1_DIR = REPO_ROOT / "your_solution" / "stage1-single-agent"
STAGE3_DIR = REPO_ROOT / "your_solution" / "stage3-agents"
EVIDENCE_DIR = PROJECT_CODE_DIR / "evidence"

load_dotenv(PROJECT_CODE_DIR / ".env")
load_dotenv(REPO_ROOT / ".env")


def env(name: str, default: str | None = None) -> str | None:
    value = os.getenv(name)
    if value is None or value.strip() == "":
        return default
    return value.strip()


def llm_provider() -> str:
    explicit = env("LLM_PROVIDER")
    if explicit:
        return explicit.lower()
    if env("OPENAI_API_KEY"):
        return "openai"
    return "ollama"


def llm_model() -> str:
    provider = llm_provider()
    if provider == "openai":
        return env("OPENAI_MODEL", env("LLM_MODEL", "gpt-4o-mini")) or "gpt-4o-mini"
    return env("LLM_MODEL", "qwen2.5:7b") or "qwen2.5:7b"


def llm_temperature() -> float:
    return float(env("LLM_TEMPERATURE", "0.1") or "0.1")


def llm_timeout() -> float:
    return float(env("LLM_TIMEOUT_SEC", "180") or "180")


def llm_max_retries() -> int:
    return int(env("LLM_MAX_RETRIES", "3") or "3")
