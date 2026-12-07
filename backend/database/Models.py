"""Database models for the AI Multilingual Audio Translator."""

from sqlalchemy import (
    Column, Integer, String, Float, DateTime, Text, 
    Boolean, JSON, Index
)
from sqlalchemy.sql import func

from database.base import Base


class UploadedFile(Base):
    """Model for uploaded files."""
    __tablename__ = "uploaded_files"
    
    id = Column(Integer, primary_key=True, index=True)
    filename = Column(String(255), nullable=False, unique=True)
    original_filename = Column(String(255), nullable=False)
    file_path = Column(String(500), nullable=False)
    file_type = Column(String(50), nullable=False)  # "audio" or "video"
    file_size = Column(Integer, nullable=False)
    mime_type = Column(String(100))
    uploaded_at = Column(DateTime(timezone=True), server_default=func.now())
    status = Column(String(50), default="pending")  # pending, processing, completed, failed
    
    # Media processing metadata
    duration = Column(Float, nullable=True)
    source_language = Column(String(10), nullable=True)
    
    # Classification
    is_processed = Column(Boolean, default=False)
    error_message = Column(Text, nullable=True)


class Job(Base):
    """Model for processing jobs."""
    __tablename__ = "jobs"
    
    id = Column(Integer, primary_key=True, index=True)
    job_id = Column(String(100), unique=True, nullable=False, index=True)
    
    # File reference
    uploaded_file_id = Column(Integer, nullable=True)
    file_path = Column(String(500), nullable=True)
    file_type = Column(String(50), nullable=True)  # "audio" or "video"
    
    # Processing status
    status = Column(String(50), default="pending")  # pending, processing, completed, failed, cancelled
    current_stage = Column(String(100), default="queued")
    progress_percent = Column(Integer, default=0)
    
    # Language processing
    source_language = Column(String(10), nullable=True)
    target_languages = Column(JSON, nullable=True)  # List of target language codes
    
    # Transcription
    transcript = Column(Text, nullable=True)
    transcription_language = Column(String(10), nullable=True)
    transcription_timestamp = Column(DateTime(timezone=True), nullable=True)
    
    # Translation
    translated_text = Column(Text, nullable=True)
    translation_status = Column(String(50), default="pending")
    
    # TTS generation
    tts_status = Column(String(50), default="pending")  # pending, generating, completed, failed
    generated_audio_paths = Column(JSON, nullable=True)  # Dict of language -> file path
    
    # Output
    output_zip_path = Column(String(500), nullable=True)
    completed_at = Column(DateTime(timezone=True), nullable=True)
    
    # Timestamps
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now()
    )
    
    # Indexes
    __table_args__ = (
        Index('idx_job_status', 'status'),
        Index('idx_job_source_lang', 'source_language'),
    )


class TargetLanguage(Base):
    """Model for target language selections per job."""
    __tablename__ = "target_languages"
    
    id = Column(Integer, primary_key=True, index=True)
    job_id = Column(Integer, nullable=False, index=True)
    language_code = Column(String(10), nullable=False)
    language_name = Column(String(100), nullable=False)
    order_index = Column(Integer, default=0)
    
    __table_args__ = (
        Index('idx_target_job_lang', 'job_id', 'language_code'),
    )


class TranslationResult(Base):
    """Model for translation results per segment/language."""
    __tablename__ = "translation_results"
    
    id = Column(Integer, primary_key=True, index=True)
    job_id = Column(String(100), nullable=False, index=True)
    language_code = Column(String(10), nullable=False)
    original_text = Column(Text, nullable=False)
    translated_text = Column(Text, nullable=False)
    segment_id = Column(Integer, nullable=True)
    order_index = Column(Integer, default=0)
    
    created_at = Column(DateTime(timezone=True), server_default=func.now())


class GeneratedAudio(Base):
    """Model for generated audio files."""
    __tablename__ = "generated_audio"
    
    id = Column(Integer, primary_key=True, index=True)
    job_id = Column(String(100), nullable=False, index=True)
    language_code = Column(String(10), nullable=False)
    audio_path = Column(String(500), nullable=False)
    audio_format = Column(String(10), default="mp3")
    duration = Column(Float, nullable=True)
    file_size = Column(Integer, nullable=True)
    status = Column(String(50), default="pending")  # pending, generated, failed
    
    created_at = Column(DateTime(timezone=True), server_default=func.now())


class ModelConfiguration(Base):
    """Model configuration per job or globally."""
    __tablename__ = "model_configurations"
    
    id = Column(Integer, primary_key=True, index=True)
    model_name = Column(String(200), nullable=False, unique=True)
    model_type = Column(String(50), nullable=False)  # "asr", "translation", "tts"
    model_path = Column(String(500), nullable=True)
    device = Column(String(20), default="cpu")
    is_loaded = Column(Boolean, default=False)
    loaded_at = Column(DateTime(timezone=True), nullable=True)
    parameters = Column(JSON, nullable=True)  # Additional model parameters
    
    created_at = Column(DateTime(timezone=True), server_default=func.now())