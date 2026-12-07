"""API v1 endpoints for the AI Multilingual Audio Translator."""

from fastapi import APIRouter, UploadFile, File, Form, HTTPException, Depends
from fastapi.responses import FileResponse
from typing import Optional
from sqlalchemy.orm import Session

from database.base import get_db, init_db
from database.Models import UploadedFile, Job, TargetLanguage, GeneratedAudio
from app.services.job_service import JobService
from app.services.pipeline import PipelineService
from ai.language_registry import LanguageRegistry

router = APIRouter(tags=["v1"])


@router.post("/upload")
async def upload_file(
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
):
    """Upload an audio or video file."""
    # Validate file
    if not file.filename:
        raise HTTPException(status_code=400, detail="No filename provided")

    # Validate file extension
    ext = file.filename.rsplit(".", 1)[-1].lower() if "." in file.filename else ""
    allowed_extensions = {"mp3", "wav", "mp4", "mov", "mkv", "avi", "webm"}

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
    from pathlib import Path
    import uuid
    file_ext = Path(file.filename).suffix
    unique_filename = f"{uuid.uuid4()}{file_ext}"
    file_path = Path("storage/uploads") / unique_filename

    with open(file_path, "wb") as f:
        f.write(content)

    # Create database record
    from database.Models import UploadedFile as DBUploadedFile
    db_file = DBUploadedFile(
        filename=unique_filename,
        original_filename=file.filename,
        file_path=str(file_path),
        file_type="video" if ext in {"mp4", "mov", "mkv", "avi", "webm"} else "audio",
        file_size=len(content),
        mime_type=file.content_type,
    )

    db.add(db_file)
    db.commit()
    db.refresh(db_file)

    # Create job record
    from database.Models import Job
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
    target_languages: str = Form(...),  # Comma-separated language names
    source_language: Optional[str] = Form(None),  # Optional source language
    db: Session = Depends(get_db),
):
    """Start video dubbing pipeline.
    
    Args:
        job_id: Job identifier
        target_languages: Comma-separated list of target language names
        source_language: Original language (auto-detected if not provided)
        
    Returns:
        Job start response
    """
    from database.Models import Job, UploadedFile
    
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
    lang_names = [l.strip() for l in target_languages.split(",") if l.strip()]
    
    # Convert language names to codes
    language_codes = []
    for lang_name in lang_names:
        lang_code = LanguageRegistry.get_language_code(lang_name)
        # Check if translation + TTS supported
        if LanguageRegistry.check_translation_support(
            job.source_language or "en", lang_code
        ):
            language_codes.append(lang_code)
        else:
            logger.warning(f"Language not supported: {lang_name} ({lang_code})")
    
    job.target_languages = language_codes
    
    # Detect source language if not provided
    if not job.source_language and source_language:
        job.source_language = source_language
    elif not job.source_language:
        # Auto-detect from video
        import asyncio
        loop = asyncio.get_event_loop()
        pipeline = PipelineService(db=db)
        detection_result = loop.run_until_complete(
            pipeline._detect_language(Path(uploaded_file.file_path))
        )
        job.source_language = detection_result
    
    job.status = "processing"
    db.commit()
    
    # Run processing pipeline
    import asyncio
    loop = asyncio.get_event_loop()
    result = loop.run_until_complete(
        pipeline.process_job(
            job_id,
            Path(job.file_path),
            language_codes,
            source_language=job.source_language,
        )
    )
    
    return {
        "job_id": job_id,
        "status": result.get("status", "processing"),
        "message": "Video dubbing pipeline started.",
        "source_language": result.get("source_language"),
        "target_languages": result.get("target_languages", []),
        "elapsed_time": result.get("elapsed_time", 0),
    }


@router.get("/jobs/{job_id}")
async def get_job_status(
    job_id: str,
    db: Session = Depends(get_db),
):
    """Get job status and progress."""
    from database.Models import Job, UploadedFile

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
        from database.Models import GeneratedAudio
        audios = db.query(GeneratedAudio).filter(GeneratedAudio.job_id == job.job_id).all()
        response["generated_audios"] = [
            {
                "language_code": a.language_code,
                "audio_path": a.audio_path,
                "duration": a.duration,
                "file_size": a.file_size,
                "status": a.status,
            }
            for a in audios
        ]

        # Get zip path
        if job.output_zip_path:
            response["zip_available"] = True
            response["zip_path"] = job.output_zip_path
        else:
            response["zip_available"] = False

    elif job.status == "failed":
        response["error_message"] = job.error_message

    return response


@router.get("/jobs")
async def list_jobs(
    db: Session = Depends(get_db),
    limit: int = 50,
):
    """List all jobs (recent)."""
    from database.Models import Job
    import logging
    logger = logging.getLogger(__name__)

    try:
        jobs = db.query(Job).order_by(Job.created_at.desc()).limit(limit).all()
        logger.info(f"Found {len(jobs)} jobs")

        result = [
            {
                "job_id": j.job_id,
                "status": j.status,
                "source_language": j.source_language,
                "target_languages": j.target_languages or [],
                "created_at": j.created_at.isoformat() if j.created_at else None,
            }
            for j in jobs
        ]
        logger.info(f"Returning: {result}")
        return result
    except Exception as e:
        logger.error(f"Error in list_jobs: {e}", exc_info=True)
        raise


@router.post("/jobs/{job_id}/cancel")
async def cancel_job(
    job_id: str,
    db: Session = Depends(get_db),
):
    """Cancel a processing job."""
    from database.Models import Job

    job = db.query(Job).filter(Job.job_id == job_id).first()
    if not job:
        raise HTTPException(status_code=404, detail=f"Job {job_id} not found")

    if job.status in ["completed", "failed", "cancelled"]:
        raise HTTPException(
            status_code=400,
            detail=f"Cannot cancel job in status: {job.status}",
        )

    job.status = "cancelled"
    job.current_stage = "cancelled"
    job.progress_percent = 0
    db.commit()

    return {
        "job_id": job_id,
        "status": "cancelled",
        "message": "Job cancelled successfully.",
    }


@router.get("/jobs/{job_id}/transcript")
async def get_transcript(
    job_id: str,
    db: Session = Depends(get_db),
):
    """Get transcription transcript for a job."""
    from database.Models import Job, TranslationResult

    job = db.query(Job).filter(Job.job_id == job_id).first()
    if not job:
        raise HTTPException(status_code=404, detail=f"Job {job_id} not found")

    if job.status != "completed":
        raise HTTPException(
            status_code=400,
            detail=f"Transcript not available. Job status: {job.status}",
        )

    # Get translation results
    results = db.query(TranslationResult).filter(
        TranslationResult.job_id == job_id
    ).all()

    transcript = {
        "job_id": job_id,
        "source_language": job.source_language,
        "target_languages": job.target_languages or [],
        "segments": [],
    }

    for result in results:
        transcript["segments"].append({
            "language": result.language_code,
            "original_text": result.original_text,
            "translated_text": result.translated_text,
            "segment_id": result.segment_id,
        })

    return transcript


@router.put("/jobs/{job_id}/transcript")
async def update_transcript(
    job_id: str,
    transcript_text: str = Form(...),
    db: Session = Depends(get_db),
):
    """Update/fix the transcript for a job."""
    from database.Models import Job

    job = db.query(Job).filter(Job.job_id == job_id).first()
    if not job:
        raise HTTPException(status_code=404, detail=f"Job {job_id} not found")

    job.transcript = transcript_text
    db.commit()

    return {"job_id": job_id, "transcript": transcript_text}


@router.get("/jobs/{job_id}/results")
async def get_results(
    job_id: str,
    db: Session = Depends(get_db),
):
    """Get processing results for a job."""
    from database.Models import Job, GeneratedAudio

    job = db.query(Job).filter(Job.job_id == job_id).first()
    if not job:
        raise HTTPException(status_code=404, detail=f"Job {job_id} not found")

    # Get generated audio files
    audios = db.query(GeneratedAudio).filter(GeneratedAudio.job_id == job_id).all()

    return {
        "job_id": job_id,
        "status": job.status,
        "source_language": job.source_language,
        "target_languages": job.target_languages or [],
        "generated_audios": [
            {
                "language_code": a.language_code,
                "audio_path": a.audio_path,
                "format": a.audio_format,
                "duration": a.duration,
                "file_size": a.file_size,
                "download_url": f"/api/v1/download/{a.id}",
            }
            for a in audios
        ],
        "zip_available": job.output_zip_path and Path(job.output_zip_path).exists(),
        "zip_download_url": f"/api/v1/download/{job_id}/zip" if job.output_zip_path else None,
    }


@router.get("/download/{file_id}")
async def download_file(
    file_id: int,
    db: Session = Depends(get_db),
):
    """Download a specific generated audio file."""
    from database.Models import GeneratedAudio
    from pathlib import Path

    audio = db.query(GeneratedAudio).filter(GeneratedAudio.id == file_id).first()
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
    from database.Models import Job, GeneratedAudio
    from pathlib import Path
    import zipfile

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
    """Get supported languages."""
    from ai.language_registry import SUPPORTED_LANGUAGES_list as SUPPORTED_LANGUAGES, check_translation_support, check_tts_support

    return {
        "languages": SUPPORTED_LANGUAGES,
        "translation_capabilities": {
            lang["code"]: {
                "name": lang["name"],
                "supports_tts": check_tts_support(lang["code"]),
                "supported_targets": LanguageRegistry.get_supported_target_languages(lang["code"]),
            }
            for lang in SUPPORTED_LANGUAGES
        },
    }


@router.get("/models")
async def list_models():
    """Get model status."""
    from ai.Model_manager import ModelManager

    return ModelManager.get_model_status()


@router.get("/system/health")
async def system_health():
    """System health check."""
    from ai.Model_manager import ModelManager

    return {
        "status": "healthy",
        "device": ModelManager.get_instance().device,
        "cuda_available": ModelManager.get_instance().is_cuda_available(),
    }