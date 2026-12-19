from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    docs_root: Path = Path("D:/NEET_CHATBOT_DOCS")
    database_url: str = "postgresql://neet:neet_dev_password@localhost:5432/neet_study"
    local_llm_base_url: str = "http://localhost:11434"
    local_llm_model: str = "qwen2.5:7b"
    # Context window sent to Ollama. Ollama silently truncates the START of an over-long prompt,
    # which is where the answer rules live, so set it explicitly (5 chunks + prompt is ~3k tokens).
    local_llm_num_ctx: int = 8192

    # Embeddings: the SAME model must be used for indexing, evaluation and production.
    # Its output size must match VECTOR(768) in db/init.sql.
    embedding_model: str = "nomic-embed-text"
    embedding_dim: int = 768

    # Second model for verifying generated questions (Track A/C question bank): any free-tier
    # OpenAI-compatible endpoint, e.g. Groq (https://api.groq.com/openai/v1) or Gemini
    # (https://generativelanguage.googleapis.com/v1beta/openai). Model names change often:
    # list the current ones with `uv run python scripts/generate_trackc_questions.py models`.
    verifier_base_url: str = "https://api.groq.com/openai/v1"
    verifier_api_key: str = ""
    verifier_model: str = ""
    # Seconds between verifier calls, to stay under free-tier per-minute limits.
    verifier_min_interval_s: float = 2.5

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")


settings = Settings()
