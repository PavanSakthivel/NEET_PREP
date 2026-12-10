from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    docs_root: Path = Path("D:/NEET_CHATBOT_DOCS")
    database_url: str = "postgresql://neet:neet_dev_password@localhost:5432/neet_study"
    local_llm_base_url: str = "http://localhost:11434"
    local_llm_model: str = "qwen2.5:7b"

    # Embeddings: the SAME model must be used for indexing, evaluation and production.
    # Its output size must match VECTOR(768) in db/init.sql.
    embedding_model: str = "nomic-embed-text"
    embedding_dim: int = 768

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")


settings = Settings()
