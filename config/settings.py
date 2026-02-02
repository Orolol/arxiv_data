from pathlib import Path
from typing import Optional
from pydantic_settings import BaseSettings
from pydantic import Field, model_validator


# Determine base directory
BASE_DIR = Path(__file__).parent.parent.resolve()


class Settings(BaseSettings):
    """Application settings with environment variable support."""

    # Base paths - computed from BASE_DIR
    base_dir: Path = BASE_DIR
    data_dir: Path = BASE_DIR / "data"
    pdf_dir: Path = BASE_DIR / "data" / "pdfs"
    markdown_dir: Path = BASE_DIR / "data" / "markdown"

    # Database
    sqlite_path: Path = BASE_DIR / "data" / "arxiv.db"
    lancedb_path: Path = BASE_DIR / "data" / "lancedb"

    # arXiv settings
    arxiv_categories: list[str] = Field(
        default=["cs.LG", "cs.CL", "cs.AI", "stat.ML"]
    )
    arxiv_delay_seconds: float = Field(default=3.0)
    arxiv_page_size: int = Field(default=500)
    arxiv_num_retries: int = Field(default=5)

    # Embedding settings
    embedding_model: str = Field(default="Qwen/Qwen3-Embedding-0.6B")
    embedding_dimension: int = Field(default=1024)
    embedding_batch_size: int = Field(default=32)

    # Chunking settings (legacy)
    chunk_size: int = Field(default=1024)
    chunk_overlap: int = Field(default=100)
    min_chunk_size: int = Field(default=100)

    # Hierarchical chunking settings (v2)
    enable_hierarchical_chunking: bool = Field(default=True)
    summary_chunk_max_tokens: int = Field(default=512)
    section_chunk_max_tokens: int = Field(default=1024)
    atomic_chunk_max_tokens: int = Field(default=256)
    atomic_chunk_min_tokens: int = Field(default=50)

    # Entity extraction settings
    enable_entity_extraction: bool = Field(default=True)
    use_llm_for_classification: bool = Field(default=False)
    entity_extraction_llm: str = Field(default="Qwen/Qwen2.5-3B-Instruct")
    extract_atomic_facts: bool = Field(default=True)

    # API settings
    api_host: str = Field(default="0.0.0.0")
    api_port: int = Field(default=8000)

    # UI settings
    template_dir: Path = BASE_DIR / "src" / "ui" / "templates"
    static_dir: Path = BASE_DIR / "src" / "ui" / "static"

    # Observability settings
    log_level: str = Field(default="INFO")
    log_format: str = Field(default="json")  # 'json' or 'console'

    # Scheduler settings
    sync_hour: int = Field(default=6)
    sync_minute: int = Field(default=0)

    # LLM Provider settings
    llm_provider: str = Field(default="api")  # 'api' or 'local'
    llm_model: str = Field(default="openrouter/google/gemini-3-flash-preview")
    llm_api_key: Optional[str] = Field(default=None)
    llm_base_url: Optional[str] = Field(default=None)
    llm_max_tokens: int = Field(default=4096)
    llm_reasoning_effort: Optional[str] = Field(default=None)
    llm_local_model: str = Field(default="Qwen/Qwen2.5-3B-Instruct")

    model_config = {
        "env_prefix": "ARXIV_KB_",
        "env_file": ".env",
        "extra": "ignore",
    }

    @model_validator(mode="after")
    def create_directories(self):
        """Ensure directories exist after validation."""
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.pdf_dir.mkdir(parents=True, exist_ok=True)
        self.markdown_dir.mkdir(parents=True, exist_ok=True)
        self.lancedb_path.mkdir(parents=True, exist_ok=True)
        return self


# Global settings instance
settings = Settings()
