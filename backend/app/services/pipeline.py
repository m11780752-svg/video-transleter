"""Main pipeline service for AI Video Translation Platform.

Orchestrates the complete workflow:
Video Upload → Audio Extraction → Speech Recognition → Transcript Generation
→ Language Translation → Text-to-Speech → Audio Synchronization → ZIP Generation → Download
"""

import asyncio
import logging
import time
import json
import os
import shutil
import subprocess
import zipfile
from datetime import datetime
from fractions import Fraction
from pathlib import Path
from typing import Dict, Any, Optional, List

import imageio_ffmpeg

from database.Models import Job, GeneratedAudio

# FFmpeg path: use imageio-ffmpeg bundled binary if system ffmpeg not available
try:
    _FFMPEG_PATH = imageio_ffmpeg.get_ffmpeg_exe()
    # Verify it's actually executable
    if not os.path.isfile(_FFMPEG_PATH):
        _FFMPEG_PATH = "ffmpeg"
    _FFMPEG_DIR = os.path.dirname(_FFMPEG_PATH)
except Exception:
    _FFMPEG_PATH = "ffmpeg"
    _FFMPEG_DIR = ""

# Add FFmpeg directory to PATH so all subprocess.run("ffmpeg", ...) calls work
if _FFMPEG_DIR and _FFMPEG_DIR not in os.environ.get("PATH", ""):
    os.environ["PATH"] = _FFMPEG_DIR + ";" + os.environ.get("PATH", "")

def get_ffmpeg_cmd(args):
    """Get FFmpeg command with proper path resolution."""
    return [_FFMPEG_PATH] + args

logger = logging.getLogger(__name__)


class PipelineService:
    """Main pipeline service for AI Video Translation Platform."""
    
    def __init__(self, db_session=None):
        self.db = db_session
        self.video_processor = None  # Will be initialized lazily
        self.audio_processor = None  # Will be initialized lazily
        self.language_registry = None  # Will be initialized lazily
        self.model_manager = None  # Will be initialized lazily
        
        # Pipeline configuration
        self.chunk_duration = 60  # seconds for audio chunking
        self.max_retries = 3
    
    def _get_video_processor(self):
        """Lazy initialization of video processor."""
        if self.video_processor is None:
            import sys
            import os
            # Ensure we can import from the backend directory
            backend_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
            if backend_dir not in sys.path:
                sys.path.insert(0, backend_dir)
            from media.video_processor import VideoProcessor
            from media.audio_processor import AudioProcessor
            self.audio_processor = AudioProcessor()
            self.video_processor = VideoProcessor(self.audio_processor)
        return self.video_processor
    
    def _get_language_registry(self):
        """Lazy initialization of language registry."""
        if self.language_registry is None:
            import sys
            import os
            backend_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
            if backend_dir not in sys.path:
                sys.path.insert(0, backend_dir)
            from ai.language_registry import LanguageRegistry
            self.language_registry = LanguageRegistry
        return self.language_registry
    
    def _get_model_manager(self):
        """Lazy initialization of model manager."""
        if self.model_manager is None:
            import sys
            import os
            backend_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
            if backend_dir not in sys.path:
                sys.path.insert(0, backend_dir)
            from ai.Model_manager import ModelManager
            self.model_manager = ModelManager.get_instance()
        return self.model_manager
    
    def _get_audio_synchronizer(self):
        """Lazy initialization of audio synchronizer."""
        import sys
        import os
        backend_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        if backend_dir not in sys.path:
            sys.path.insert(0, backend_dir)
        from media.audio_synchronizer import AudioSynchronizer
        return AudioSynchronizer()
    
    def _get_seamless_engine(self):
        """Lazy initialization of SeamlessM4T engine."""
        import sys
        import os
        backend_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        if backend_dir not in sys.path:
            sys.path.insert(0, backend_dir)
        from ai.seamless_engine import SeamlessM4TEngine
        return SeamlessM4TEngine()

    async def process_job(
        self,
        job_id: str,
        video_path: Path,
        target_languages: List[str],
        source_language: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Execute the complete video translation pipeline.
        
        Args:
            job_id: Job identifier
            video_path: Path to the uploaded video file
            target_languages: List of target language codes
            source_language: Original language (auto-detected if None)
            
        Returns:
            Dict with pipeline results
        """
        start_time = time.time()
        logger.info(f"Starting video translation pipeline for job {job_id}")
        
        try:
            # Step 1: Validate video
            logger.info(f"Job {job_id}: Step 1 - Video validation")
            self._update_progress(job_id, "validating", 5)
            self._validate_video(video_path)
            
            if self._check_cancelled(job_id):
                return {"job_id": job_id, "status": "cancelled", "elapsed_time": time.time() - start_time}
            
            # Step 2: Extract audio from video
            logger.info(f"Job {job_id}: Step 2 - Audio extraction")
            self._update_progress(job_id, "extracting_audio", 10)
            extracted_audio = await self._extract_audio(video_path)
            
            if self._check_cancelled(job_id):
                return {"job_id": job_id, "status": "cancelled", "elapsed_time": time.time() - start_time}
            
            # Step 3: Detect or use provided source language
            logger.info(f"Job {job_id}: Step 3 - Language detection")
            self._update_progress(job_id, "detecting_language", 15)
            if source_language is None:
                source_language = await self._detect_language(extracted_audio["audio_path"])
            else:
                # Validate the provided source language
                lang_registry = self._get_language_registry()
                if not lang_registry.check_translation_support(
                    source_language, source_language
                ):
                    logger.warning(f"Source language {source_language} may not be supported")
            
            # Update job with detected source language
            if self.db:
                job = self.db.query(Job).filter(Job.job_id == job_id).first()
                if job:
                    job.source_language = source_language
                    job.transcription_language = source_language
                    self.db.commit()
            
            if self._check_cancelled(job_id):
                return {"job_id": job_id, "status": "cancelled", "elapsed_time": time.time() - start_time}
            
            # Step 4: Speech-to-text transcription
            logger.info(f"Job {job_id}: Step 4 - Speech transcription")
            self._update_progress(job_id, "transcribing", 25)
            transcript_result = await self._transcribe_audio(extracted_audio["audio_path"], source_language)
            
            if self._check_cancelled(job_id):
                return {"job_id": job_id, "status": "cancelled", "elapsed_time": time.time() - start_time}
            
            # Check if transcription is empty
            if not transcript_result["text"] or not transcript_result["text"].strip():
                logger.warning(f"Job {job_id}: Transcription returned empty text")
                self._update_progress(job_id, "failed", 0, error="No speech detected in video")
                return {
                    "job_id": job_id,
                    "status": "failed",
                    "error": "No speech detected in video",
                    "elapsed_time": time.time() - start_time,
                }
            
            # Save transcript to job
            if self.db:
                job = self.db.query(Job).filter(Job.job_id == job_id).first()
                if job:
                    job.transcript = transcript_result["text"]
                    job.transcription_timestamp = datetime.utcnow()
                    # Normalize file_path to absolute path (DB stores relative paths)
                    if job.file_path:
                        from pathlib import Path
                        backend_dir = Path(__file__).parent.parent
                        job.file_path = str(backend_dir / Path(job.file_path).name)
                    self.db.commit()
            
            if self._check_cancelled(job_id):
                return {"job_id": job_id, "status": "cancelled", "elapsed_time": time.time() - start_time}
            
            # Step 5: Translation and TTS for each target language using SeamlessM4T
            logger.info(f"Job {job_id}: Step 5 - Translation and TTS generation using SeamlessM4T")
            generated_audios = []
            
            segments = transcript_result.get("segments", [])
            if not segments:
                logger.warning(f"Job {job_id}: No segments in transcription, using fallback")
                segments = [{"start": 0, "end": extracted_audio.get("duration", 0), "text": transcript_result["text"]}]
            
            # Check if SeamlessM4T supports the target languages
            seamless_engine = self._get_seamless_engine()
            supported_langs = seamless_engine.get_supported_languages()
            
            for i, target_lang in enumerate(target_languages):
                # Check for cancellation before each language
                if self._check_cancelled(job_id):
                    return {"job_id": job_id, "status": "cancelled", "elapsed_time": time.time() - start_time}
                
                # Check if translation and TTS are supported
                lang_registry = self._get_language_registry()
                if not lang_registry.check_translation_support(source_language, target_lang):
                    logger.warning(f"Translation not supported: {source_language} -> {target_lang}")
                    continue
                
                if not lang_registry.check_tts_support(target_lang):
                    logger.warning(f"TTS not supported for: {target_lang}")
                    continue
                
                # Check if SeamlessM4T supports this language for S2ST
                if not seamless_engine._is_s2st_supported(target_lang):
                    logger.warning(f"SeamlessM4T does not support S2ST for {target_lang}, falling back to text-only translation")
                    # Fall back to text-only translation with existing pipeline
                    await self._process_legacy_translation(job_id, i, target_lang, source_language, segments, 
                                                          generated_audios, video_path, extracted_audio, 
                                                          transcript_result, target_languages)
                    continue
                
                # Use SeamlessM4T for Speech-to-Speech translation
                self._update_progress(
                    job_id, 
                    "translating", 
                    25 + (40 * (i + 1) // max(len(target_languages), 1))
                )
                
                logger.info(f"Job {job_id}: Using SeamlessM4T for {target_lang} translation")
                
                # Create progress callback for SeamlessM4T with cancellation check
                def seamless_progress_callback(stage, percent, message):
                    # Check for cancellation during translation
                    if self._check_cancelled(job_id):
                        raise RuntimeError(f"Job {job_id} was cancelled during {target_lang} translation")
                    
                    # Map SeamlessM4T stages to overall progress
                    # Base progress for this language (0-100% per language)
                    lang_base = (40 * i) // max(len(target_languages), 1)
                    lang_range = 40 // max(len(target_languages), 1)
                    overall_percent = 25 + lang_base + int(lang_range * percent / 100)
                    self._update_progress(job_id, f"translating_{stage}", overall_percent)
                    logger.info(f"Job {job_id} [{target_lang}]: {stage} - {percent}% - {message}")
                
                try:
                    # Use SeamlessM4T for speech-to-speech translation with chunking
                    self._update_progress(job_id, "synchronizing", 70 + (10 * (i + 1) // max(len(target_languages), 1)))
                    
                    sync_result = seamless_engine.translate_speech_chunked(
                        audio_path=extracted_audio["audio_path"],
                        source_lang=source_language,
                        target_lang=target_lang,
                        progress_callback=seamless_progress_callback,
                    )
                    
                    # Check for cancellation after translation
                    if self._check_cancelled(job_id):
                        return {"job_id": job_id, "status": "cancelled", "elapsed_time": time.time() - start_time}
                    
                    logger.info(f"SeamlessM4T result for {target_lang}: {sync_result}")
                    
                    if sync_result.get("audio_path") and Path(sync_result["audio_path"]).exists():
                        source_audio_path = Path(sync_result["audio_path"])
                        audio_path = Path("storage/outputs") / f"synced_{target_lang}_{job_id}.wav"
                        synchronized_result = self._get_audio_synchronizer().synchronize_full_audio(
                            source_audio_path,
                            video_path,
                            audio_path,
                            target_sr=16000,
                        )
                        sync_result.update(synchronized_result)
                        if source_audio_path != audio_path:
                            source_audio_path.unlink(missing_ok=True)

                        # Convert to MP3 for final output
                        output_dir = Path("storage/outputs")
                        output_dir.mkdir(parents=True, exist_ok=True)
                        mp3_output_path = output_dir / f"{target_lang}_{job_id}.mp3"
                        
                        cmd = [
                            _FFMPEG_PATH, "-i", str(sync_result["audio_path"]),
                            "-codec:a", "libmp3lame",
                            "-qscale:a", "2",
                            "-y",
                            str(mp3_output_path)
                        ]
                        result = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
                        if result.returncode == 0 and mp3_output_path.exists():
                            final_audio_path = mp3_output_path
                            audio_path.unlink(missing_ok=True)
                        else:
                            logger.warning(f"MP3 conversion failed for {target_lang}, using WAV")
                            final_audio_path = Path(sync_result["audio_path"])
                        
                        final_duration = self._get_audio_duration(final_audio_path)
                        file_size = final_audio_path.stat().st_size if final_audio_path.exists() else 0
                        
                        # Save to database
                        db_audio_id = None
                        if self.db and final_audio_path.exists():
                            db_audio = GeneratedAudio(
                                job_id=job_id,
                                language_code=target_lang,
                                audio_path=str(final_audio_path),
                                audio_format="mp3" if final_audio_path.suffix == ".mp3" else "wav",
                                duration=sync_result.get("duration", 0),
                                file_size=file_size,
                                status="generated",
                            )
                            self.db.add(db_audio)
                            self.db.commit()
                            db_audio_id = db_audio.id
                        
                        audio_result = {
                            "id": db_audio_id,
                            "language": target_lang,
                            "language_name": self._get_language_registry().get_language_name(target_lang),
                            "audio_path": str(final_audio_path),
                            "duration": sync_result.get("duration", 0),
                            "format": "mp3" if final_audio_path.suffix == ".mp3" else "wav",
                            "synced": sync_result.get("duration_match", False)
                        }
                        generated_audios.append(audio_result)
                        
                        logger.info(f"✓ {target_lang} audio generated successfully: {sync_result.get('duration', 0):.2f}s")
                        
                    else:
                        logger.error(f"No audio output from SeamlessM4T for {target_lang}")
                        # Fallback to legacy method
                        await self._process_legacy_translation(job_id, i, target_lang, source_language, segments, 
                                                              generated_audios, video_path, extracted_audio, 
                                                              transcript_result, target_languages)
                        
                except Exception as e:
                    logger.error(f"SeamlessM4T translation failed for {target_lang}: {e}")
                    # Fallback to legacy method
                    await self._process_legacy_translation(job_id, i, target_lang, source_language, segments, 
                                                          generated_audios, video_path, extracted_audio, 
                                                              transcript_result, target_languages)
            
            # Step 6: Generate ZIP bundle
            logger.info(f"Job {job_id}: Step 6 - Generating ZIP bundle")
            self._update_progress(job_id, "generating_zip", 90)
            
            zip_path = await self._generate_zip(
                job_id, generated_audios, transcript_result, video_path
            )
            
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
        supported = {'.mp4', '.mov', '.mkv'}
        if ext not in supported:
            raise ValueError(f"Unsupported video format: {ext}. Supported: {supported}")
    
    async def _extract_audio(self, video_path: Path) -> Dict[str, Any]:
        """Extract audio from video file."""
        processor = self._get_video_processor()
        
        # Extract audio to temp file
        output_dir = Path("storage/extracted")
        output_dir.mkdir(parents=True, exist_ok=True)
        output_path = output_dir / f"extracted_{video_path.stem}.wav"
        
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
        import sys
        import os
        backend_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        if backend_dir not in sys.path:
            sys.path.insert(0, backend_dir)
        from ai.asr_engine import ASREngine
        
        manager = self._get_model_manager()
        # Use tiny model for faster CPU processing
        asr = ASREngine(model_name="tiny", device=manager.device)
        asr.set_manager(manager)
        asr.load()
        
        result = asr.detect_language(Path(audio_path))
        return result.get("language", "en")
    
    async def _transcribe_audio(self, audio_path: Path, language: Optional[str] = None) -> Dict[str, Any]:
        """Transcribe audio to text with timestamps."""
        import sys
        import os
        backend_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        if backend_dir not in sys.path:
            sys.path.insert(0, backend_dir)
        from ai.asr_engine import ASREngine
        
        manager = self._get_model_manager()
        # Use tiny model for faster CPU processing
        asr = ASREngine(model_name="tiny", device=manager.device)
        asr.set_manager(manager)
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
        import sys
        import os
        backend_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        if backend_dir not in sys.path:
            sys.path.insert(0, backend_dir)
        from ai.translation_engine import TranslationEngine
        
        translator = TranslationEngine(
            source_lang=source_lang,
            target_lang=target_lang
        )
        
        return translator.translate(text)
    
    async def _generate_tts(
        self, text: str, target_lang: str, job_id: str, segment_idx: int
    ) -> Dict[str, Any]:
        """Generate TTS audio for translated text."""
        import sys
        import os
        backend_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        if backend_dir not in sys.path:
            sys.path.insert(0, backend_dir)
        from ai.tts_engine import TTSCodec
        
        manager = self._get_model_manager()
        tts = TTSCodec(target_lang=target_lang, device=manager.device)
        tts.load()
        
        result = tts.generate_speech(text=text)
        
        # Save to database
        audio_path = result.get("audio_path", "")
        audio_format = result.get("format", "mp3")
        duration = result.get("duration", 0)
        
        if self.db and audio_path and Path(audio_path).exists():
            file_size = Path(audio_path).stat().st_size
            
            db_audio = GeneratedAudio(
                job_id=job_id,
                language_code=target_lang,
                audio_path=audio_path,
                audio_format=audio_format,
                duration=duration,
                file_size=file_size,
                status="generated",
            )
            self.db.add(db_audio)
            self.db.commit()
            db_audio_id = db_audio.id
        else:
            db_audio_id = None
        
        return {
            "id": db_audio_id,
            "language": target_lang,
            "language_name": self._get_language_registry().get_language_name(target_lang),
            "audio_path": audio_path,
            "duration": duration,
            "format": audio_format,
        }
    
    def _probe_video(self, video_path: Path) -> Dict[str, Any]:
        """Read video stream properties and decoded frame count with FFprobe."""
        cmd = [
            "ffprobe", "-v", "error", "-count_frames",
            "-show_entries",
            "format=duration:stream=codec_type,codec_name,width,height,"
            "r_frame_rate,avg_frame_rate,start_time,duration,nb_read_frames",
            "-of", "json", str(video_path)
        ]
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=300)
        if result.returncode != 0:
            raise RuntimeError(f"FFprobe failed for {video_path}: {result.stderr}")

        probe = json.loads(result.stdout)
        video_stream = next(
            (stream for stream in probe.get("streams", [])
             if stream.get("codec_type") == "video"),
            None
        )
        if not video_stream:
            raise ValueError(f"No video stream found in {video_path}")

        duration_value = video_stream.get("duration")
        if duration_value in (None, "N/A"):
            duration_value = probe.get("format", {}).get("duration")
        if duration_value in (None, "N/A"):
            raise ValueError(f"Could not determine video duration for {video_path}")

        return {
            "video_stream": video_stream,
            "duration": float(duration_value),
            "format_duration": float(
                probe.get("format", {}).get("duration") or duration_value
            ),
            "streams": probe.get("streams", []),
        }

    def _create_translated_video(
        self,
        video_path: Path,
        audio_path: Path,
        target_lang: str,
        job_id: str,
        source_probe: Dict[str, Any],
    ) -> Path:
        """Replace only the audio stream and preserve source video packets/timestamps."""
        if not audio_path.is_file():
            raise FileNotFoundError(f"Translated audio not found: {audio_path}")

        source_stream = source_probe["video_stream"]
        video_duration = source_probe["duration"]
        video_start_value = source_stream.get("start_time")
        video_start = (
            float(video_start_value)
            if video_start_value not in (None, "N/A")
            else 0.0
        )
        output_dir = Path("storage/outputs")
        output_dir.mkdir(parents=True, exist_ok=True)
        output_path = output_dir / f"translated_{target_lang}_{job_id}{video_path.suffix.lower()}"

        cmd = [
            _FFMPEG_PATH, "-v", "error",
            "-i", str(video_path),
            "-itsoffset", str(video_start), "-i", str(audio_path),
            "-map", "0:v:0", "-map", "1:a:0",
            "-map_metadata", "0",
            "-c:v", "copy",
            "-c:a", "aac", "-b:a", "192k",
            "-af",
            f"apad=whole_dur={video_duration},"
            f"atrim=duration={video_duration}",
        ]
        if output_path.suffix in {".mp4", ".mov"}:
            cmd.extend(["-movflags", "+faststart"])
        cmd.extend(["-y", str(output_path)])

        result = subprocess.run(cmd, capture_output=True, text=True, timeout=600)
        if result.returncode != 0:
            output_path.unlink(missing_ok=True)
            raise RuntimeError(f"FFmpeg video/audio mux failed: {result.stderr}")

        output_probe = self._probe_video(output_path)
        output_stream = output_probe["video_stream"]
        try:
            frame_rate = float(Fraction(source_stream.get("avg_frame_rate", "0/0")))
        except (TypeError, ValueError, ZeroDivisionError):
            frame_rate = 0.0
        frame_tolerance = 1.0 / frame_rate if frame_rate > 0 else 1.0 / 30.0

        output_audio_stream = next(
            (stream for stream in output_probe["streams"]
             if stream.get("codec_type") == "audio"),
            None
        )
        audio_duration_value = (
            output_audio_stream.get("duration") if output_audio_stream else None
        )
        if audio_duration_value in (None, "N/A"):
            audio_duration_value = output_probe["format_duration"]
        video_output_start = output_stream.get("start_time")
        audio_output_start = (
            output_audio_stream.get("start_time") if output_audio_stream else None
        )
        try:
            timestamps_aligned = abs(
                float(audio_output_start) - float(video_output_start)
            ) <= frame_tolerance
        except (TypeError, ValueError):
            timestamps_aligned = audio_output_start == video_output_start

        if (
            output_stream.get("codec_name") != source_stream.get("codec_name")
            or output_stream.get("width") != source_stream.get("width")
            or output_stream.get("height") != source_stream.get("height")
            or output_stream.get("r_frame_rate") != source_stream.get("r_frame_rate")
            or output_stream.get("avg_frame_rate") != source_stream.get("avg_frame_rate")
            or output_stream.get("nb_read_frames") != source_stream.get("nb_read_frames")
            or abs(output_probe["duration"] - video_duration) > frame_tolerance
            or output_audio_stream is None
            or abs(float(audio_duration_value) - video_duration) > frame_tolerance
            or not timestamps_aligned
        ):
            output_path.unlink(missing_ok=True)
            raise RuntimeError(
                f"Translated video validation failed for {target_lang}: "
                f"source={source_probe}, output={output_probe}"
            )

        return output_path

    async def _generate_zip(
        self, job_id: str, generated_audios: List[Dict[str, Any]],
        transcript_result: Dict[str, Any], video_path: Path
    ) -> Optional[Path]:
        """Generate a ZIP bundle of translated audio, muxed videos, and transcript."""
        output_dir = Path("storage/outputs")
        output_dir.mkdir(parents=True, exist_ok=True)
        
        zip_path = output_dir / f"translated_audio_{job_id}.zip"
        
        # Create files to include in ZIP
        zip_files = []
        source_probe = self._probe_video(video_path)
        
        # Add translated audio and video streams
        for audio in generated_audios:
            audio_path = Path(audio.get("audio_path", ""))
            if not audio_path.is_file():
                raise FileNotFoundError(f"Generated audio is missing: {audio_path}")
            language = audio.get("language", "audio")
            translated_video = self._create_translated_video(
                video_path, audio_path, language, job_id, source_probe
            )
            zip_files.append((audio_path, f"{language}{audio_path.suffix}"))
            zip_files.append((translated_video, translated_video.name))
        
        # Add transcript text file
        transcript_path = output_dir / f"transcript_{job_id}.txt"
        with open(transcript_path, "w", encoding="utf-8") as f:
            f.write(transcript_result.get("text", ""))
        zip_files.append((transcript_path, "transcript.txt"))
        
        # Create ZIP
        with zipfile.ZipFile(str(zip_path), 'w', zipfile.ZIP_DEFLATED) as zf:
            for file_path, arcname in zip_files:
                compression = (
                    zipfile.ZIP_STORED
                    if file_path.suffix.lower() in {".mp4", ".mov", ".mkv"}
                    else zipfile.ZIP_DEFLATED
                )
                zf.write(str(file_path), arcname=arcname, compress_type=compression)
        
        # Clean up transcript file from filesystem
        if transcript_path.exists():
            transcript_path.unlink()
        
        # Update job with zip path
        if self.db:
            job = self.db.query(Job).filter(Job.job_id == job_id).first()
            if job:
                job.output_zip_path = str(zip_path)
                job.completed_at = datetime.utcnow()
                self.db.commit()
        
        return zip_path
    
    def _get_audio_duration(self, audio_path: Path) -> float:
        """Get audio duration in seconds using ffprobe."""
        try:
            cmd = [
                "ffprobe", "-v", "quiet",
                "-show_entries", "format=duration",
                "-of", "default=noprint_wrappers=1:nokey=1",
                str(audio_path)
            ]
            result = subprocess.run(cmd, capture_output=True, text=True, timeout=10)
            if result.returncode == 0:
                return float(result.stdout.strip())
        except Exception:
            pass
        return 0.0
    
    def _check_cancelled(self, job_id: str) -> bool:
        """Check if job was cancelled externally.
        
        Returns:
            True if job was cancelled, False otherwise.
        """
        if not self.db:
            return False
        try:
            job = self.db.query(Job).filter(Job.job_id == job_id).first()
            if job and job.status == "cancelled":
                logger.info(f"Job {job_id} was cancelled")
                return True
            return False
        except Exception:
            return False
            
    def _update_progress(
        self, job_id: str, stage: str, percent: int, error: Optional[str] = None
    ):
        """Update job progress in database."""
        # Check for cancellation before updating
        if self._check_cancelled(job_id):
            raise RuntimeError(f"Job {job_id} was cancelled")
            
        try:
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
                    # Note: updated_at is auto-updated by SQLAlchemy
                    self.db.commit()
        except Exception as e:
            logger.warning(f"Failed to update progress for job {job_id}: {e}")
            try:
                if self.db:
                    self.db.rollback()
            except Exception:
                pass

    async def _process_legacy_translation(
        self, job_id: str, lang_index: int, target_lang: str, source_language: str,
        segments: List[Dict[str, Any]], generated_audios: List[Dict[str, Any]],
        video_path: Path, extracted_audio: Dict[str, Any],
        transcript_result: Dict[str, Any], target_languages: List[str]
    ):
        """Fallback method using the original translation + TTS pipeline."""
        logger.info(f"Job {job_id}: Using legacy translation pipeline for {target_lang}")
        
        lang_registry = self._get_language_registry()
        if not lang_registry.check_translation_support(source_language, target_lang):
            logger.warning(f"Translation not supported: {source_language} -> {target_lang}")
            return
        
        if not lang_registry.check_tts_support(target_lang):
            logger.warning(f"TTS not supported for: {target_lang}")
            return
        
        # Translate each segment individually (preserving timestamps)
        self._update_progress(
            job_id, 
            "translating", 
            25 + (40 * (len(target_languages) // max(len(target_languages), 1)))
        )
        
        translated_segments = []
        for seg_idx, segment in enumerate(segments):
            segment_text = segment.get("text", "").strip()
            if not segment_text:
                continue
            
            translated_text = await self._translate_text(
                segment_text, source_lang=source_language, target_lang=target_lang
            )
            
            translated_segments.append({
                "start": segment.get("start", 0),
                "end": segment.get("end", 0),
                "text": translated_text,
                "original_text": segment.get("text", "")
            })
        
        # Generate TTS for each translated segment
        tts_audio_paths = []
        for seg_idx, trans_segment in enumerate(translated_segments):
            seg_text = trans_segment.get("text", "").strip()
            if not seg_text:
                continue
            
            audio_result = await self._generate_tts(
                seg_text, target_lang, job_id, seg_idx
            )
            generated_path = Path(audio_result.get("audio_path", ""))
            if not generated_path.is_file():
                raise RuntimeError(f"TTS audio was not generated for segment {seg_idx}")
            
            tts_audio_paths.append({
                "path": generated_path,
                "start": trans_segment.get("start", 0),
                "end": trans_segment.get("end", 0),
                "duration": audio_result.get("duration", 0)
            })
        
        # Synchronize segments to match original video timing
        logger.info(f"Job {job_id}: Synchronizing {target_lang} audio to original video timing")
        self._update_progress(job_id, "synchronizing", 70)
        
        synchronizer = self._get_audio_synchronizer()
        
        valid_tts_segments = [
            item for item in tts_audio_paths if item["path"].exists()
        ]
        sync_segments = [
            {"start": item["start"], "end": item["end"], "text": ""}
            for item in valid_tts_segments
        ]
        tts_paths = [item["path"] for item in valid_tts_segments]
        
        if not tts_paths:
            logger.warning(f"No valid TTS audio for {target_lang}, skipping")
            return
        
        # Create output path for synchronized audio
        output_dir = Path("storage/outputs")
        output_dir.mkdir(parents=True, exist_ok=True)
        synced_output_path = output_dir / f"synced_{target_lang}_{job_id}.wav"
        
        try:
            sync_result = synchronizer.synchronize_segments(
                segments=sync_segments,
                tts_audio_paths=tts_paths,
                video_path=video_path,
                output_path=synced_output_path,
                target_sr=16000
            )
            
            logger.info(f"Synchronization result for {target_lang}: {sync_result}")
            
            if sync_result.get("duration_match", False):
                logger.info(f"✓ {target_lang} audio synchronized successfully: {sync_result['duration']:.2f}s")
            else:
                logger.warning(f"⚠ {target_lang} audio duration mismatch: {sync_result['duration']:.2f}s vs target {sync_result['target_duration']:.2f}s")
            
            # Convert to MP3 for final output
            output_dir = Path("storage/outputs")
            output_dir.mkdir(parents=True, exist_ok=True)
            mp3_output_path = output_dir / f"{target_lang}_{job_id}.mp3"
            cmd = [
                _FFMPEG_PATH, "-i", str(synced_output_path),
                "-codec:a", "libmp3lame",
                "-qscale:a", "2",
                "-y",
                str(mp3_output_path)
            ]
            result = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
            if result.returncode == 0 and mp3_output_path.exists():
                final_audio_path = mp3_output_path
                synced_output_path.unlink(missing_ok=True)
            else:
                logger.warning(f"MP3 conversion failed for {target_lang}, using WAV")
                final_audio_path = synced_output_path
            
            final_duration = self._get_audio_duration(final_audio_path)
            file_size = final_audio_path.stat().st_size if final_audio_path.exists() else 0
            
            # Save to database
            db_audio_id = None
            if self.db and final_audio_path.exists():
                db_audio = GeneratedAudio(
                    job_id=job_id,
                    language_code=target_lang,
                    audio_path=str(final_audio_path),
                    audio_format="mp3" if final_audio_path.suffix == ".mp3" else "wav",
                    duration=sync_result.get("duration", 0),
                    file_size=file_size,
                    status="generated",
                )
                self.db.add(db_audio)
                self.db.commit()
                db_audio_id = db_audio.id
            
            audio_result = {
                "id": db_audio_id,
                "language": target_lang,
                "language_name": self._get_language_registry().get_language_name(target_lang),
                "audio_path": str(final_audio_path),
                "duration": sync_result.get("duration", 0),
                "format": "mp3" if final_audio_path.suffix == ".mp3" else "wav",
                "synced": sync_result.get("duration_match", False)
            }
            generated_audios.append(audio_result)
            
        except Exception as e:
            logger.error(f"Synchronization failed for {target_lang}: {e}")
            # Fallback: use unsynced audio
            if tts_audio_paths:
                first_audio = tts_audio_paths[0]
                if first_audio["path"].exists():
                    # Convert to MP3 as fallback
                    fallback_mp3 = output_dir / f"{target_lang}_{job_id}_fallback.mp3"
                    cmd = [
                        _FFMPEG_PATH, "-i", str(first_audio["path"]),
                        "-codec:a", "libmp3lame", "-qscale:a", "2", "-y",
                        str(fallback_mp3)
                    ]
                    subprocess.run(cmd, capture_output=True, timeout=30)
                    if fallback_mp3.exists():
                        duration = self._get_audio_duration(fallback_mp3)
                        file_size = fallback_mp3.stat().st_size
                        audio_result = {
                            "id": None,
                            "language": target_lang,
                            "language_name": self._get_language_registry().get_language_name(target_lang),
                            "audio_path": str(fallback_mp3),
                            "duration": duration,
                            "format": "mp3",
                            "synced": False
                        }
                        generated_audios.append(audio_result)