"""API v1 endpoints for the AI Video Translation Platform."""

from fastapi import APIRouter, UploadFile, File, Form, HTTPException, Depends
from fastapi.responses import FileResponse
from typing import Optional, List
from pathlib import Path
import uuid
import logging
import zipfile
from sqlalchemy.orm import Session

from database.base import get_db, init_db
from database.Models import UploadedFile, Job, GeneratedAudio
from app.services.pipeline import PipelineService
from ai.language_registry import LanguageRegistry

router = APIRouter(tags=["v1"])

logger = logging.getLogger(__name__)


@router.post("/upload")
async def upload_file(
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
):
    """Upload a video file."""
    # Validate file
    if not file.filename:
        raise HTTPException(status_code=400, detail="No filename provided")

    # Validate file extension
    ext = file.filename.rsplit(".", 1)[-1].lower() if "." in file.filename else ""
    allowed_extensions = {"mp4", "mov", "mkv"}

    if ext not in allowed_extensions:
        raise HTTPException(
            status_code=400,
            detail=f"File type not allowed. Allowed: {', '.join(allowed_extensions)}",
        )

    # Validate file size
    content = await file.read()
    max_size = 100 * 1024 * 1024  # 100MB
    if len(content) > max_size:
        raise HTTPException(status_code=400, detail=f"File too large. Max: {max_size // (1024*1024)}MB")

    # Save file
    file_ext = Path(file.filename).suffix
    unique_filename = f"{uuid.uuid4()}{file_ext}"
    file_path = Path("storage/uploads") / unique_filename
    file_path.parent.mkdir(parents=True, exist_ok=True)

    with open(file_path, "wb") as f:
        f.write(content)

    # Create database record
    db_file = UploadedFile(
        filename=unique_filename,
        original_filename=file.filename,
        file_path=str(file_path),
        file_path=str(file_path.resolve()),
        file_size=len(content),
        mime_type=file.content_type,
    )

    db.add(db_file)
    db.commit()
    db.refresh(db_file)

    # Create job record
    job_id = f"job_{db_file.id}_{uuid.uuid4().hex[:8]}"
    job = Job(
        job_id=job_id,
        uploaded_file_id=db_file.id,
        file_path=str(file_path),
        file_type=db_file.file_type,
        source_language=None,
        target_languages=[],
        status="pending",
    )

    db.add(job)
    db.commit()
    db.refresh(job)

    return {
        "job_id": job.job_id,
        "file_id": db_file.id,
        "filename": file.filename,
        "file_path": str(file_path),
        "file_type": db_file.file_type,
        "status": job.status,
        "message": "File uploaded successfully. Use /jobs/{job_id}/start to start processing.",
    }


@router.post("/jobs/{job_id}/start")
async def start_translation(
    job_id: str,
    target_languages: str = Form(...),  # Comma-separated language codes
    source_language: Optional[str] = Form(None),  # Optional source language
    db: Session = Depends(get_db),
):
    """Queue video translation job for background worker processing.
    
    Args:
        job_id: Job identifier
        target_languages: Comma-separated list of target language codes (e.g., "hi,pa,es")
        source_language: Original language (auto-detected if not provided)
        
    Returns:
        Job queued response
    """
    # Get job
    job = db.query(Job).filter(Job.job_id == job_id).first()
    if not job:
        raise HTTPException(status_code=404, detail=f"Job {job_id} not found")
    
    if job.status != "pending":
        raise HTTPException(
            status_code=400, 
            detail=f"Job already in status: {job.status}"
        )
    
    # Get uploaded file
    uploaded_file = db.query(UploadedFile).filter(UploadedFile.id == job.uploaded_file_id).first()
    if not uploaded_file:
        raise HTTPException(status_code=404, detail="Uploaded file not found")
    
    # Parse target languages
    lang_codes = [l.strip() for l in target_languages.split(",") if l.strip()]
    
    # Validate language codes
    valid_codes = []
    for lang_code in lang_codes:
        if lang_code in LanguageRegistry.LANGUAGE_MAP:
            # Check if TTS supported for target language
            if LanguageRegistry.check_tts_support(lang_code):
                valid_codes.append(lang_code)
            else:
                logger.warning(f"TTS not supported for: {lang_code}")
        else:
            logger.warning(f"Invalid language code: {lang_code}")
    
    if not valid_codes:
        raise HTTPException(status_code=400, detail="No valid target languages selected")
    
    job.target_languages = valid_codes
    
    # Set source language if provided
    if source_language:
        job.source_language = source_language
    
    # Mark as queued for worker to pick up
    job.status = "queued"
    job.current_stage = "queued"
    job.progress_percent = 0
    job.retry_count = 0
    db.commit()
    
    return {
        "job_id": job_id,
        "status": "queued",
        "message": "Video translation job queued for background worker.",
        "source_language": job.source_language,
        "target_languages": valid_codes,
        "elapsed_time": 0,
    }


@router.get("/jobs/{job_id}")
async def get_job_status(
    job_id: str,
    db: Session = Depends(get_db),
):
    """Get job status and progress."""
    job = db.query(Job).filter(Job.job_id == job_id).first()
    if not job:
        raise HTTPException(status_code=404, detail=f"Job {job_id} not found")

    # Get file info
    uploaded_file = None
    if job.uploaded_file_id:
        uploaded_file = db.query(UploadedFile).filter(UploadedFile.id == job.uploaded_file_id).first()

    # Build response
    response = {
        "job_id": job.job_id,
        "status": job.status,
        "progress_percent": job.progress_percent,
        "current_stage": job.current_stage,
        "source_language": job.source_language,
        "target_languages": job.target_languages or [],
        "created_at": job.created_at.isoformat() if job.created_at else None,
        "completed_at": job.completed_at.isoformat() if job.completed_at else None,
    }

    if uploaded_file:
        response["filename"] = uploaded_file.original_filename
        response["file_type"] = uploaded_file.file_type

    # Add results if completed
    if job.status == "completed":
        audios = db.query(GeneratedAudio).filter(GeneratedAudio.job_id == job.job_id).all()
        response["generated_audios"] = [
            {
                "id": a.id,
                "language_code": a.language_code,
                "language_name": LanguageRegistry.get_language_name(a.language_code),
                "audio_path": a.audio_path,
                "duration": a.duration,
                "file_size": a.file_size,
                "status": a.status,
            }
            for a in audios
        ]

        # Get zip path
        if job.output_zip_path and Path(job.output_zip_path).exists():
            response["zip_available"] = True
            response["zip_path"] = job.output_zip_path
        else:
            response["zip_available"] = False

    elif job.status == "failed":
        response["error_message"] = job.error_message

    return response


@router.post("/jobs/{job_id}/cancel")
async def cancel_job(
    job_id: str,
    db: Session = Depends(get_db),
):
    """Cancel a pending or processing job.
    
    Args:
        job_id: Job identifier
        
    Returns:
        Cancellation response
    """
    job = db.query(Job).filter(Job.job_id == job_id).first()
    if not job:
        raise HTTPException(status_code=404, detail=f"Job {job_id} not found")
    
    if job.status not in ("pending", "queued", "processing"):
        raise HTTPException(
            status_code=400,
            detail=f"Cannot cancel job in status: {job.status}"
        )
    
    job.status = "cancelled"
    job.current_stage = "cancelled"
    job.error_message = "Cancelled by user"
    db.commit()
    
    return {
        "job_id": job_id,
        "status": "cancelled",
        "message": "Job cancelled successfully",
    }


@router.get("/download/{audio_id}")
async def download_audio(
    audio_id: int,
    db: Session = Depends(get_db),
):
    """Download a specific generated audio file."""
    audio = db.query(GeneratedAudio).filter(GeneratedAudio.id == audio_id).first()
    if not audio:
        raise HTTPException(status_code=404, detail="Audio file not found")

    audio_path = Path(audio.audio_path)
    if not audio_path.exists():
        raise HTTPException(status_code=404, detail="Audio file not found on disk")

    return FileResponse(
        path=str(audio_path),
        filename=f"{audio.language_code}.mp3",
        media_type="audio/mpeg",
    )


@router.get("/download/{job_id}/zip")
async def download_zip(
    job_id: str,
    db: Session = Depends(get_db),
):
    """Download ZIP bundle of all generated audio files."""
    job = db.query(Job).filter(Job.job_id == job_id).first()
    if not job:
        raise HTTPException(status_code=404, detail=f"Job {job_id} not found")

    if job.status != "completed":
        raise HTTPException(
            status_code=400,
            detail=f"ZIP not available. Job status: {job.status}",
        )

    zip_path = Path(job.output_zip_path)
    if not zip_path.exists():
        raise HTTPException(status_code=404, detail="ZIP bundle not found")

    return FileResponse(
        path=str(zip_path),
        filename="translated_audio_bundle.zip",
        media_type="application/zip",
    )


@router.get("/languages")
async def list_languages():
    """Get supported languages with TTS support."""
    supported = []
    for lang in LanguageRegistry.SUPPORTED_LANGUAGES:
        code = lang["code"]
        if LanguageRegistry.check_tts_support(code):
            supported.append({
                "code": code,
                "name": lang["name"],
                "supports_tts": True,
            })
    
    return {
        "languages": supported,
    }


@router.get("/system/health")
async def system_health():
    """System health check."""
    from ai.Model_manager import ModelManager
    manager = ModelManager.get_instance()
    return {
        "status": "healthy",
        "device": manager.device,
        "cuda_available": manager.is_cuda_available(),
    }