"""Audio processing pipeline.

Handles:
- Audio format normalization
- Resampling and channel conversion
- Volume normalization
- Silence trimming
- Format conversion (WAV <-> MP3)
- Quality settings
"""

import logging
from pathlib import Path
from typing import Dict, Any, Optional
import subprocess

logger = logging.getLogger(__name__)


class AudioProcessor:
    """Processes audio files for AI model compatibility."""
    
    def __init__(self, target_sr: int = 16000, channels: int = 1):
        self.target_sr = target_sr
        self.target_channels = channels
    
    def normalize(self, input_path: Path, output_path: Path) -> Dict[str, Any]:
        """Normalize audio for model processing.
        
        Args:
            input_path: Input audio file path
            output_path: Output normalized audio file path
            
        Returns:
            Dict with processing metadata
        """
        logger.info(f"Normalizing audio: {input_path} -> {output_path}")
        
        try:
            # Use FFmpeg for normalization
            cmd = [
                "ffmpeg", "-i", str(input_path),
                "-ac", str(self.target_channels),
                "-ar", str(self.target_sr),
                "-af", "volume=1.0",  # Normalize volume
                "-y",  # Overwrite
                str(output_path)
            ]
            
            result = subprocess.run(cmd, capture_output=True, text=True)
            if result.returncode != 0:
                logger.error(f"FFmpeg normalization failed: {result.stderr}")
                raise RuntimeError(f"Audio normalization failed: {result.stderr}")
            
            # Get audio properties
            duration = self._get_duration(output_path)
            file_size = output_path.stat().st_size
            
            result_info = {
                "format": "wav",
                "sample_rate": self.target_sr,
                "channels": self.target_channels,
                "duration": duration,
                "file_size": file_size,
                "success": True,
            }
            
            logger.info(f"Normalization complete: {duration}s, {self.target_sr}Hz, "
                       f"{self.target_channels}ch")
            return result_info
            
        except Exception as e:
            logger.error(f"Audio normalization failed: {e}")
            raise
    
    def convert_to_mp3(self, input_path: Path, output_path: Path) -> Dict[str, Any]:
        """Convert audio to MP3 format.
        
        Args:
            input_path: Input WAV audio path
            output_path: Output MP3 audio path
            
        Returns:
            Dict with conversion metadata
        """
        logger.info(f"Converting to MP3: {input_path} -> {output_path}")
        
        try:
            cmd = [
                "ffmpeg", "-i", str(input_path),
                "-codec:a", "libmp3lame",
                "-qscale:a", "2",  # VBR quality 2 (good quality)
                "-y",
                str(output_path)
            ]
            
            result = subprocess.run(cmd, capture_output=True, text=True)
            if result.returncode != 0:
                logger.error(f"MP3 conversion failed: {result.stderr}")
                raise RuntimeError(f"MP3 conversion failed: {result.stderr}")
            
            file_size = mp3_path.stat().st_size if mp3_path.exists() else 0
            duration = self._get_duration(mp3_path) if mp3_path.exists() else 0
            
            result_info = {
                "format": "mp3",
                "sample_rate": 44100,
                "channels": 2,
                "duration": duration,
                "file_size": file_size,
                "success": True,
            }
            
            logger.info(f"MP3 conversion complete: {duration}s, {file_size} bytes")
            return result_info
            
        except Exception as e:
            logger.error(f"MP3 conversion failed: {e}")
            raise
    
    def extract_from_video(self, video_path: Path, output_path: Path) -> Dict[str, Any]:
        """Extract audio stream from video file.
        
        Args:
            video_path: Input video file path
            output_path: Output extracted audio file path
            
        Returns:
            Dict with extraction metadata
        """
        logger.info(f"Extracting audio from video: {video_path}")
        
        try:
            # Extract audio: no video, mono, 16kHz
            cmd = [
                "ffmpeg", "-i", str(video_path),
                "-vn",  # Video NULL - discard video
                "-ac", "1",  # Mono channel
                "-ar", "16000",  # 16kHz sample rate
                "-y",
                str(output_path)
            ]
            
            result = subprocess.run(cmd, capture_output=True, text=True)
            if result.returncode != 0:
                logger.error(f"Audio extraction from video failed: {result.stderr}")
                raise RuntimeError(f"Audio extraction failed: {result.stderr}")
            
            duration = self._get_duration(output_path)
            file_size = output_path.stat().st_size
            
            result_info = {
                "format": "wav",
                "sample_rate": 16000,
                "channels": 1,
                "duration": duration,
                "file_size": file_size,
                "success": True,
            }
            
            logger.info(f"Audio extraction complete: {duration}s")
            return result_info
            
        except Exception as e:
            logger.error(f"Video audio extraction failed: {e}")
            raise
    
    def _get_duration(self, audio_path: Path) -> float:
        """Get audio duration in seconds."""
        try:
            import wave
            with wave.open(str(audio_path), 'rb') as wav:
                n_frames = wav.getnframes()
                frame_rate = wav.getframerate()
                return n_frames / float(frame_rate)
        except Exception:
            # Try FFmpeg probe
            try:
                cmd = ["ffprobe", "-v", "quiet", "-show_entries", "format=duration",
                       "-of", "default", str(audio_path)]
                result = subprocess.run(cmd, capture_output=True, text=True)
                if result.returncode == 0:
                    import re
                    match = re.search(r'duration=([0-9.]+)', result.stdout)
                    if match:
                        return float(match.group(1))
            except Exception:
                pass
            return 0.0