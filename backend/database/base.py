"""Database base and session management."""

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, DeclarativeBase

# Database configuration
# Using SQLite for local development
DB_PATH = "sqlite:///./storage/app.db"

# Create engine with appropriate settings
engine = create_engine(
    DB_PATH,
    connect_args={"check_same_thread": False},  # Required for SQLite
    echo=False,  # Set to True for SQL debugging
)

# Session factory
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


class Base(DeclarativeBase):
    """Base class for SQLAlchemy models."""
    pass


def get_db():
    """Dependency to get database session."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def init_db():
    """Initialize database tables."""
    from backend.database.Models import UploadedFile, Job, TargetLanguage, TranslationResult, GeneratedAudio, ModelConfiguration
    Base.metadata.create_all(bind=engine)
    print(f"Database initialized at: {DB_PATH}")