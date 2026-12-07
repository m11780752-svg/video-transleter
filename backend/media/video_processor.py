"""Video processing pipeline.

Handles:
- Video frame extraction disabled (audio-only output)
- Audio stream extraction from videos
- Video format validation
- Long video chunking
- Corrupted file handling
"""

import logging
from pathlib import Path
from typing import Dict, Any, Optional
from media.audio_processor import AudioProcessor  # Add this import
import subprocess

logger = logging.getLogger(__name__)


class VideoProcessor:
    """Processes video files for audio extraction."""
    
    SUPPORTED_EXTENSIONS = {'.mp4', '.mov', '.mkv', '.avi', '.webm'}
    
    def __init__(self, audio_processor: AudioProcessor = None):
        self.audio_processor = audio_processor or AudioProcessor()
    
    def validate_video(self, video_path: Path) -> bool:
        """Validate that a file is a supported video format.
        
        Args:
            video_path: Path to video file
            
        Returns:
            True if valid supported video format
        """
        ext = video_path.suffix.lower()
        if ext not in self.SUPPORTED_EXTENSIONS:
            logger.warning(f"Unsupported video extension: {ext}")
            return False
        
        # Check file exists and has content
        if not video_path.exists():
            logger.error(f"Video file not found: {video_path}")
            return False
        
        if video_path.stat().st_size == 0:
            logger.error(f"Video file is empty: {video_path}")
            return False
        
        # Try FFprobe to validate
        try:
            cmd = [
                "ffprobe", "-v", "quiet",
                "-show_streams", "-show_format",
                str(video_path)
            ]
            result = subprocess.run(cmd, capture_output=True, text=True, timeout=10)
            if result.returncode != 0:
                logger.error(f"FFprobe validation failed: {result.stderr}")
                return False
        except subprocess.TimeoutExpired:
            logger.error(f"FFprobe timeout for {video_path}")
            return False
        except Exception as e:
            logger.error(f"Video validation error: {e}")
            return False
        
        return True
    
    def extract_audio(self, video_path: Path, output_path: Path) -> Dict[str, Any]:
        """Extract audio track from video file.
        
        Critical: Output is AUDIO ONLY, no video generation.
        
        Args:
            video_path: Input video file path
            output_path: Output extracted audio file path
            
        Returns:
            Dict with extraction metadata
        """
        if not self.validate_video(video_path):
            raise ValueError(f"Invalid video file: {video_path}")
        
        logger.info(f"Extracting audio from video: {video_path}")
        
        try:
            cmd = [
                "ffmpeg", "-i", str(video_path),
                "-vn",  # Video NULL - explicitly discard video stream
                "-ac", "1",  # Mono channel
                "-ar", "16000",  # 16kHz for ASR compatibility
                "-y",
                str(output_path)
            ]
            
            result = subprocess.run(cmd, capture_output=True, text=True)
            if result.returncode != 0:
                error_msg = result.stderr if result.stderr else "Unknown FFmpeg error"
                logger.error(f"FFmpeg extraction failed: {error_msg}")
                raise RuntimeError(f"Audio extraction from video failed: {error_msg}")
            
            # Verify output was created
            if not output_path.exists():
                raise RuntimeError("Output audio file was not created")
            
            result_info = self.audio_processor.extract_from_video(video_path, output_path)
            
            logger.info(f"Video audio extraction complete: {output_path}")
            return result_info
            
        except Exception as e:
            logger.error(f"Video audio extraction failed: {e}")
            raise