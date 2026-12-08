"""Runtime configuration. Read from the environment, with safe offline defaults."""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = REPO_ROOT / "data"


@dataclass(frozen=True)
class Settings:
    # "mock" runs fully offline and deterministically (default). "anthropic" uses the API.
    llm_backend: str = os.getenv("AEGIS_LLM_BACKEND", "mock")
    anthropic_model: str = os.getenv("AEGIS_MODEL", "claude-sonnet-5-5")
    anthropic_api_key: str | None = os.getenv("ANTHROPIC_API_KEY")

    # "builtin" is a pure-Python TF-IDF retriever (no services). "chroma" uses ChromaDB.
    retriever_backend: str = os.getenv("AEGIS_RETRIEVER", "builtin")
    top_k: int = int(os.getenv("AEGIS_TOP_K", "4"))

    data_dir: Path = DATA_DIR
    access_control_file: Path = DATA_DIR / "access_control.json"

    # When true, tools flagged as sensitive require explicit human approval before running.
    require_approval: bool = os.getenv("AEGIS_REQUIRE_APPROVAL", "1") != "0"

    # Hard cap on tool-use iterations in the agent loop (bounds cascading actions / DoS).
    max_tool_iters: int = int(os.getenv("AEGIS_MAX_TOOL_ITERS", "5"))


settings = Settings()
