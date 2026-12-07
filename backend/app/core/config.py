"""Application settings loaded from environment variables."""

from pathlib import Path
from dotenv import load_dotenv

load_dotenv()


class Settings:
    """Application settings loaded from environment variables."""

    # Server settings
    PROJECT_NAME: str = "AI Multilingual Audio Translator & Dubbing Studio"
    VERSION: str = "1.0.0"
    DEBUG: bool = True

    # File settings
    MAX_UPLOAD_SIZE: int = 100 * 1024 * 1024  # 100MB
    UPLOAD_DIR: Path = Path("storage/uploads")
    EXTRACTED_DIR: Path = Path("storage/extracted")
    OUTPUT_DIR: Path = Path("storage/outputs")
    TEMP_DIR: Path = Path("storage/temp")

    # AI model settings
    DEVICE: str = "auto"  # "auto", "cpu", "cuda"
    GPU_MEMORY_LIMIT: int = 4  # GB

    # Model cache
    MODEL_CACHE_DIR: Path = Path(".model_cache")

    # Security
    SECRET_KEY: str = "dev-secret-key-change-in-production"
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 1440

    # CORS
    BACKEND_CORS_ORIGINS: list = ["http://localhost:5173", "http://127.0.0.1:5173"]


settings = Settings()