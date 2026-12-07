"""Main pipeline service for AI Video Dubbing Platform.

Orchestrates the complete workflow:
Video Upload → Audio Extraction → Speech Recognition → Transcript Generation
→ Language Translation → Text-to-Speech → Audio Synchronization → Final Video Rendering → Download
"""

import asyncio
import logging
import time
import json
from pathlib import Path
from typing import Dict, Any, Optional, List

logger = logging.getLogger(__name__)


class PipelineService:
    """Main pipeline service for AI Video Dubbing Platform."""
    
    def __init__(self, db_session=None):
        self.db = db_session
        self.video_processor = None  # Will be initialized lazily
        self.audio_processor = AudioProcessor()
        self.language_registry = LanguageRegistry.get_instance()
        self.model_manager = ModelManager.get_instance()
        
        # Pipeline configuration
        self.chunk_duration = 60  # seconds for audio chunking
        self.max_retries = 3
    
    def get_video_processor(self):
        """Lazy initialization of video processor."""
        if self.video_processor is None:
            from backend.media.video_processor import VideoProcessor
            self.video_processor = VideoProcessor(self.audio_processor)
        return self.video_processor
    
    async def process_video(
        self,
        job_id: str,
        video_path: Path,
        target_languages: List[str],
        source_language: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Execute the complete video dubbing pipeline.
        
        Args:
            job_id: Job identifier
            video_path: Path to the uploaded video file
            target_languages: List of target language codes
            source_language: Original language (auto-detected if None)
            
        Returns:
            Dict with pipeline results
        """
        start_time = time.time()
        logger.info(f"Starting video dubbing pipeline for job {job_id}")
        
        try:
            # Step 1: Validate video
            logger.info(f"Job {job_id}: Step 1 - Video validation")
            self._update_progress(job_id, "validating", 5)
            self._validate_video(video_path)
            
            # Step 2: Extract audio from video
            logger.info(f"Job {job_id}: Step 2 - Audio extraction")
            self._update_progress(job_id, "extracting_audio", 10)
            extracted_audio = await self._extract_audio(video_path)
            
            # Step 3: Detect or use provided source language
            logger.info(f"Job {job_id}: Step 3 - Language detection")
            self._update_progress(job_id, "detecting_language", 15)
            if source_language is None:
                source_language = await self._detect_language(extracted_audio["audio_path"])
            else:
                # Validate the provided source language
                if not self.language_registry.check_translation_support(
                    source_language, source_language
                ):
                    logger.warning(f"Source language {source_language} may not be supported")
            
            # Step 4: Speech-to-text transcription
            logger.info(f"Job {job_id}: Step 4 - Speech transcription")
            self._update_progress(job_id, "transcribing", 25)
            transcript_result = await self._transcribe_audio(extracted_audio["audio_path"], source_language)
            
            # Step 5: Translation for each target language
            logger.info(f"Job {job_id}: Step 5 - Translation and TTS generation")
            generated_audios = []
            
            for i, target_lang in enumerate(target_languages):
                # Check if translation and TTS are supported
                if not self.language_registry.check_translation_support(source_language, target_lang):
                    logger.warning(f"Translation not supported: {source_language} -> {target_lang}")
                    continue
                
                if not self.language_registry.check_tts_support(target_lang):
                    logger.warning(f"TTS not supported for: {target_lang}")
                    continue
                
                # Translate transcript
                self._update_progress(
                    job_id, 
                    "translating", 
                    25 + (15 * (i + 1) // max(len(target_languages), 1))
                )
                
                translated_text = await self._translate_text(
                    transcript_result["text"], source_lang=source_language, target_lang=target_lang
                )
                
                # Generate TTS audio
                audio_result = await self._generate_tts(
                    translated_text, target_lang, job_id, i
                )
                generated_audios.append(audio_result)
            
            # Step 6: Generate ZIP bundle
            logger.info(f"Job {job_id}: Step 6 - Generating ZIP bundle")
            self._update_progress(job_id, "generating_zip", 90)
            
            zip_path = await self._generate_zip(job_id, generated_audios, transcript_result)
            
            # Step 7: Update job status
            logger.info(f"Job {job_id}: Step 7 - Completing job")
            self._update_progress(job_id, "completed", 100)
            
            elapsed_time = time.time() - start_time
            logger.info(f"Job {job_id} completed in {elapsed_time:.1f}s")
            
            return {
                "job_id": job_id,
                "status": "completed",
                "source_language": source_language,
                "target_languages": target_languages,
                "transcript": transcript_result["text"],
                "generated_audios": generated_audios,
                "output_zip": str(zip_path) if zip_path else None,
                "elapsed_time": elapsed_time,
            }
            
        except Exception as e:
            logger.error(f"Job {job_id} failed: {e}", exc_info=True)
            self._update_progress(job_id, "failed", 0, error=str(e))
            return {
                "job_id": job_id,
                "status": "failed",
                "error": str(e),
                "elapsed_time": time.time() - start_time,
            }
    
    def _validate_video(self, video_path: Path):
        """Validate the video file."""
        if not video_path.exists():
            raise FileNotFoundError(f"Video file not found: {video_path}")
        
        if video_path.stat().st_size == 0:
            raise ValueError(f"Video file is empty: {video_path}")
        
        # Check extension
        ext = video_path.suffix.lower()
        supported = {'.mp4', '.mov', '.mkv', '.avi', '.webm'}
        if ext not in supported:
            raise ValueError(f"Unsupported video format: {ext}. Supported: {supported}")
    
    async def _extract_audio(self, video_path: Path) -> Dict[str, Any]:
        """Extract audio from video file."""
        processor = self.get_video_processor()
        
        # Extract audio to temp file
        output_path = Path(self.db.temp_dir) / f"extracted_{video_path.stem}.wav" if self.db else Path("storage/extracted/temp_audio.wav")
        output_path.parent.mkdir(parents=True, exist_ok=True)
        
        result = processor.extract_audio(video_path, output_path)
        
        return {
            "audio_path": str(output_path),
            "format": result.get("format", "wav"),
            "duration": result.get("duration", 0),
            "sample_rate": result.get("sample_rate", 16000),
            "channels": result.get("channels", 1),
        }
    
    async def _detect_language(self, audio_path: Path) -> str:
        """Detect the spoken language from audio."""
        from backend.ai.asr_engine import ASREngine
        
        asr = ASREngine(model_name="large-v3", device=self.model_manager.device)
        asr.set_manager(self.model_manager)
        asr.load()
        
        result = asr.detect_language(Path(audio_path))
        return result.get("language", "en")
    
    async def _transcribe_audio(self, audio_path: Path, language: Optional[str] = None) -> Dict[str, Any]:
        """Transcribe audio to text."""
        from backend.ai.asr_engine import ASREngine
        
        asr = ASREngine(model_name="large-v3", device=self.model_manager.device)
        asr.set_manager(self.model_manager)
        asr.load()
        
        result = asr.transcribe(Path(audio_path), language=language)
        
        return {
            "text": result.get("text", ""),
            "language": result.get("language", "en"),
            "segments": result.get("segments", []),
        }
    
    async def _translate_text(
        self, text: str, source_lang: str, target_lang: str
    ) -> str:
        """Translate text from source to target language."""
        from backend.ai.translation_engine import TranslationEngine
        
        translator = TranslationEngine(
            source_lang=source_lang,
            target_lang=target_lang
        )
        
        return translator.translate(text)
    
    async def _generate_tts(
        self, text: str, target_lang: str, job_id: str, segment_idx: int
    ) -> Dict[str, Any]:
        """Generate TTS audio for translated text."""
        from backend.ai.tts_engine import TTSCodec
        
        tts = TTSCodec(target_lang=target_lang, device=self.model_manager.device)
        tts.set_manager(self.model_manager)
        tts.load()
        
        result = tts.generate_speech(text=text)
        
        # Store in database if available
        # ...
        
        return {
            "language": target_lang,
            "audio_path": result.get("audio_path", ""),
            "duration": result.get("duration", 0),
            "format": result.get("format", "mp3"),
        }
    
    async def _generate_zip(
        self, job_id: str, generated_audios: List[Dict[str, Any]], 
        transcript_result: Dict[str, Any]
    ) -> Optional[Path]:
        """Generate ZIP bundle of all outputs."""
        from pathlib import Path
        import zipfile
        
        output_dir = Path("storage/outputs")
        output_dir.mkdir(parents=True, exist_ok=True)
        
        zip_path = output_dir / f"dubbing_bundle_{job_id}.zip"
        
        # Create files to include in ZIP
        zip_files = []
        
        # Add generated audio files
        for audio in generated_audios:
            audio_path = Path(audio.get("audio_path", ""))
            if audio_path.exists():
                zip_files.append(audio_path)
        
        # Add transcript text file
        transcript_path = output_dir / f"transcript_{job_id}.txt"
        with open(transcript_path, "w", encoding="utf-8") as f:
            f.write(transcript_result.get("text", ""))
        zip_files.append(transcript_path)
        
        # Create ZIP
        with zipfile.ZipFile(str(zip_path), 'w', zipfile.ZIP_DEFLATED) as zf:
            for file_path in zip_files:
                if file_path.exists():
                    zf.write(str(file_path), arcname=file_path.name)
        
        # Clean up transcript file from filesystem (keep in DB)
        if transcript_path.exists():
            transcript_path.unlink()
        
        return zip_path
    
    def _update_progress(
        self, job_id: str, stage: str, percent: int, error: Optional[str] = None
    ):
        """Update job progress in database."""
        try:
            from backend.database.Models import Job
            if self.db:
                job = self.db.query(Job).filter(Job.job_id == job_id).first()
                if job:
                    job.current_stage = stage
                    job.progress_percent = percent
                    if error:
                        job.error_message = error
                        job.status = "failed"
                    elif percent >= 100:
                        job.status = "completed"
                    job.updated_at = "__now__"  # Would use actual datetime in production
                    self.db.commit()
        except Exception as e:
            logger.warning(f"Failed to update progress for job {job_id}: {e}")