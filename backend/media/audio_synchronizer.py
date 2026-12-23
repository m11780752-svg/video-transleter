"""Audio synchronization module for video translation.

Handles:
- Segment-level TTS generation
- Speech rate adjustment (atempo) to fit original time slots
- Segment concatenation with proper timing
- Final audio duration matching original video duration
"""

import logging
import json
import subprocess
import tempfile
from pathlib import Path
from typing import Dict, List, Any, Optional

logger = logging.getLogger(__name__)


class AudioSynchronizer:
    """Synchronizes translated audio segments to match original video timing."""
    
    # Maximum allowed speech rate adjustment
    # Match FFmpeg's atempo filter range (0.5 to 2.0)
    MAX_SPEED_UP = 2.0    # 2x faster max
    MAX_SLOW_DOWN = 0.5   # 2x slower max (match FFmpeg atempo limits)
    
    def __init__(self, target_sr: int = 16000, channels: int = 1):
        self.target_sr = target_sr
        self.target_channels = channels
    
    def _get_video_duration(self, video_path: Path) -> float:
        """Get video duration in seconds using ffprobe."""
        try:
            cmd = [
                "ffprobe", "-v", "quiet",
                "-show_entries", "format=duration:stream=codec_type,duration",
                "-of", "json",
                str(video_path)
            ]
            result = subprocess.run(cmd, capture_output=True, text=True, timeout=10)
            if result.returncode == 0:
                probe = json.loads(result.stdout)
                video_stream = next(
                    (stream for stream in probe.get("streams", [])
                     if stream.get("codec_type") == "video"),
                    None
                )
                stream_duration = video_stream.get("duration") if video_stream else None
                if stream_duration not in (None, "N/A"):
                    return float(stream_duration)
                format_duration = probe.get("format", {}).get("duration")
                if format_duration not in (None, "N/A"):
                    return float(format_duration)
        except Exception as e:
            logger.warning(f"Could not get video duration: {e}")
        return 0.0
    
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
    
    def _calculate_speech_rate(self, text_duration: float, target_duration: float) -> float:
        """Calculate required speech rate adjustment.
        
        Args:
            text_duration: Duration of generated TTS audio
            target_duration: Target time slot duration (original segment duration)
            
        Returns:
            Speech rate factor (1.0 = normal speed)
        """
        if target_duration <= 0:
            return 1.0
        
        rate = text_duration / target_duration
        
        # Clamp to reasonable limits (FFmpeg atempo limits: 0.5 to 2.0)
        if rate > self.MAX_SPEED_UP:
            logger.warning(f"Required speed-up {rate:.2f}x exceeds max {self.MAX_SPEED_UP}x, capping")
            rate = self.MAX_SPEED_UP
        elif rate < self.MAX_SLOW_DOWN:
            logger.warning(f"Required slow-down {rate:.2f}x exceeds max slow {self.MAX_SLOW_DOWN}x, capping")
            rate = self.MAX_SLOW_DOWN
        
        return rate
    
    def _apply_atempo_filter(self, input_path: Path, output_path: Path, rate: float) -> bool:
        """Apply atempo filter to adjust speech rate.
        
        FFmpeg's atempo filter only supports 0.5 to 2.0 range.
        For rates outside this, chain multiple atempo filters.
        """
        try:
            # Build atempo filter chain
            # atempo supports 0.5 to 2.0
            # Chain multiple filters for rates outside this range
            filters = []
            remaining_rate = rate
            
            while remaining_rate > 2.0:
                filters.append("atempo=2.0")
                remaining_rate /= 2.0
            while remaining_rate < 0.5:
                filters.append("atempo=0.5")
                remaining_rate /= 0.5
            
            if abs(remaining_rate - 1.0) > 0.01:
                filters.append(f"atempo={remaining_rate:.4f}")
            
            filter_chain = ",".join(filters) if filters else "anull"
            
            cmd = [
                "ffmpeg", "-i", str(input_path),
                "-af", filter_chain,
                "-ar", str(self.target_sr),
                "-ac", str(self.target_channels),
                "-y",
                str(output_path)
            ]
            
            result = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
            if result.returncode != 0:
                logger.error(f"atempo filter failed: {result.stderr}")
                return False
            
            return True
            
        except Exception as e:
            logger.error(f"atempo filter error: {e}")
            return False
    
    def _legacy_trim_or_pad_audio(self, input_path: Path, output_path: Path, target_duration: float) -> bool:
        """Trim or pad audio to exact target duration.
        
        If audio is longer than target, trims it.
        If audio is shorter than target, pads with silence.
        """
        try:
            # First check current duration
            current_duration = self._get_audio_duration(input_path)
            
            if current_duration >= target_duration:
                # Audio is longer or equal - trim it
                cmd = [
                    "ffmpeg", "-i", str(input_path),
                    "-af", f"atrim=duration={target_duration},asetpts=PTS-STARTPTS",
                    "-ar", str(self.target_sr),
                    "-ac", str(self.target_channels),
                    "-y",
                    str(output_path)
                ]
            else:
                # Audio is shorter - pad with silence
                # Calculate silence duration needed
                silence_duration = target_duration - current_duration
                # Create silence and concatenate
                with tempfile.NamedTemporaryFile(suffix='.wav', delete=False) as tmp:
                    silence_path = Path(tmp.name)
                
                # Generate silence
                cmd_silence = [
                    "ffmpeg", "-f", "lavfi", "-i", 
                    f"anullsrc=r={self.target_sr}:cl={'mono' if self.target_channels == 1 else 'stereo'}",
                    "-t", str(silence_duration),
                    "-c:a", "pcm_s16le",
                    "-y", str(silence_path)
                ]
                result = subprocess.run(cmd_silence, capture_output=True, text=True, timeout=30)
                if result.returncode != 0:
                    logger.error(f"Silence generation failed: {result.stderr}")
                    return False
                
                # Concatenate original audio with silence
                with tempfile.NamedTemporaryFile(mode='w', suffix='.txt', delete=False) as tmp:
                    concat_file = Path(tmp.name)
                    tmp.write(f"file '{input_path.absolute()}'\n")
                    tmp.write(f"file '{silence_path.absolute()}'\n")
                
                cmd = [
                    "ffmpeg", "-f", "concat", "-safe", "0",
                    "-i", str(concat_file),
                    "-ar", str(self.target_sr),
                    "-ac", str(self.target_channels),
                    "-y",
                    str(output_path)
                ]
                concat_file.unlink(missing_ok=True)
                silence_path.unlink(missing_ok=True)
            
            result = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
            if result.returncode != 0:
                logger.error(f"Audio trim/pad failed: {result.stderr}")
                return False
            
            return True
            
        except Exception as e:
            logger.error(f"Audio trim/pad error: {e}")
            return False
    
    def _trim_or_pad_audio(self, input_path: Path, output_path: Path, target_duration: float) -> bool:
        """Adjust audio to the requested duration without joining separate files."""
        temp_path = None
        try:
            if target_duration <= 0:
                raise ValueError("Target audio duration must be positive")

            output_path.parent.mkdir(parents=True, exist_ok=True)
            with tempfile.NamedTemporaryFile(
                suffix=output_path.suffix or ".wav", delete=False
            ) as tmp:
                temp_path = Path(tmp.name)

            cmd = [
                "ffmpeg", "-v", "error", "-i", str(input_path),
                "-af",
                f"apad=whole_dur={target_duration},"
                f"atrim=duration={target_duration},asetpts=PTS-STARTPTS",
                "-ar", str(self.target_sr),
                "-ac", str(self.target_channels),
                "-c:a", "pcm_s16le",
                "-y", str(temp_path)
            ]
            result = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
            if result.returncode != 0:
                raise RuntimeError(f"Audio trim/pad failed: {result.stderr}")

            temp_path.replace(output_path)
            return True
        except Exception as e:
            logger.error(f"Audio trim/pad error: {e}")
            return False
        finally:
            if temp_path and temp_path.exists():
                temp_path.unlink(missing_ok=True)

    def _render_timed_segments(
        self,
        segments: List[Dict[str, Any]],
        audio_paths: List[Path],
        output_path: Path,
        target_duration: float,
    ) -> bool:
        """Place translated audio on the original timeline using segment timestamps."""
        temp_path = None
        try:
            if not segments or target_duration <= 0:
                raise ValueError("Timed audio requires segments and a positive duration")

            output_path.parent.mkdir(parents=True, exist_ok=True)
            with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tmp:
                temp_path = Path(tmp.name)

            cmd = ["ffmpeg", "-v", "error"]
            filters = []
            segment_labels = []
            input_count = 0
            for index, (segment, audio_path) in enumerate(zip(segments, audio_paths)):
                if not audio_path.exists():
                    raise FileNotFoundError(f"Translated segment audio not found: {audio_path}")

                start = max(0.0, float(segment.get("start", 0)))
                end = min(target_duration, float(segment.get("end", 0)))
                if end <= start:
                    logger.warning("Skipping segment with invalid timestamp range: %s", segment)
                    continue

                segment_duration = end - start
                audio_duration = self._get_audio_duration(audio_path)
                if audio_duration <= 0:
                    raise ValueError(f"Translated segment has no audio: {audio_path}")

                rate = self._calculate_speech_rate(audio_duration, segment_duration)
                cmd.extend(["-i", str(audio_path)])
                label = f"segment{input_count}"
                layout = "mono" if self.target_channels == 1 else "stereo"
                filters.append(
                    f"[{input_count}:a]aresample={self.target_sr},"
                    f"aformat=channel_layouts={layout},atempo={rate:.6f},"
                    f"apad=whole_dur={segment_duration},"
                    f"atrim=duration={segment_duration},asetpts=PTS-STARTPTS,"
                    f"adelay={int(round(start * 1000))}:all=1[{label}]"
                )
                segment_labels.append(f"[{label}]")
                input_count += 1

            if not segment_labels:
                raise RuntimeError("No valid timed audio segments to render")

            silence_index = input_count
            layout = "mono" if self.target_channels == 1 else "stereo"
            cmd.extend([
                "-f", "lavfi", "-t", str(target_duration), "-i",
                f"anullsrc=r={self.target_sr}:cl={layout}"
            ])
            filters.append(f"[{silence_index}:a]asetpts=PTS-STARTPTS[silence]")
            mix_inputs = "[silence]" + "".join(segment_labels)
            filters.append(
                f"{mix_inputs}amix=inputs={len(segment_labels) + 1}:"
                f"duration=first:dropout_transition=0:normalize=0,"
                f"atrim=duration={target_duration},asetpts=PTS-STARTPTS[out]"
            )
            cmd.extend([
                "-filter_complex", ";".join(filters),
                "-map", "[out]",
                "-ar", str(self.target_sr),
                "-ac", str(self.target_channels),
                "-c:a", "pcm_s16le",
                "-y", str(temp_path)
            ])

            result = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
            if result.returncode != 0:
                raise RuntimeError(f"Timed audio rendering failed: {result.stderr}")

            temp_path.replace(output_path)
            return True
        except Exception as e:
            logger.error(f"Timed audio rendering error: {e}")
            return False
        finally:
            if temp_path and temp_path.exists():
                temp_path.unlink(missing_ok=True)

    def synchronize_segments(
        self,
        segments: List[Dict[str, Any]],
        tts_audio_paths: List[Path],
        video_path: Path,
        output_path: Path,
        target_sr: int = 16000
    ) -> Dict[str, Any]:
        """Synchronize TTS segments to match original video timing.
        
        Args:
            segments: List of transcription segments with 'start', 'end', 'text'
            tts_audio_paths: Paths to TTS-generated audio for each segment
            video_path: Original video path (for duration reference)
            output_path: Final synchronized audio output path
            target_sr: Target sample rate
            
        Returns:
            Dict with synchronization results
        """
        if len(segments) != len(tts_audio_paths):
            raise ValueError("Segment count must match TTS audio paths count")

        # Get original video duration
        video_duration = self._get_video_duration(video_path)
        if video_duration <= 0:
            logger.warning("Could not get video duration, using segment end time")
            video_duration = max(s.get("end", 0) for s in segments) if segments else 0

        logger.info(f"Synchronizing {len(segments)} segments to {video_duration:.2f}s video duration")

        if not segments:
            raise RuntimeError("No valid synchronized segments produced")

        valid_segments = []
        valid_paths = []
        for index, (segment, audio_path) in enumerate(zip(segments, tts_audio_paths)):
            if not audio_path.exists():
                raise FileNotFoundError(f"TTS audio missing for segment {index}: {audio_path}")
            if self._get_audio_duration(audio_path) <= 0:
                raise ValueError(f"TTS audio has zero duration for segment {index}: {audio_path}")
            valid_segments.append(segment)
            valid_paths.append(audio_path)

        if not self._render_timed_segments(valid_segments, valid_paths, output_path, video_duration):
            raise RuntimeError("Failed to render timestamped synchronized audio")

        final_duration = self._get_audio_duration(output_path)

        return {
            "output_path": str(output_path),
            "duration": final_duration,
            "target_duration": video_duration,
            "segments_processed": len(valid_segments),
            "duration_match": abs(final_duration - video_duration) < 0.1
        }
    
    def synchronize_full_audio(
        self,
        tts_audio_path: Path,
        video_path: Path,
        output_path: Path,
        target_sr: int = 16000
    ) -> Dict[str, Any]:
        """Synchronize a single full TTS audio to match video duration (fallback method).
        
        Used when segment-level sync is not available.
        """
        video_duration = self._get_video_duration(video_path)
        tts_duration = self._get_audio_duration(tts_audio_path)
        
        if video_duration <= 0 or tts_duration <= 0:
            raise ValueError("Invalid durations")
        
        required_rate = self._calculate_speech_rate(tts_duration, video_duration)
        
        logger.info(f"Full audio sync: tts={tts_duration:.2f}s, video={video_duration:.2f}s, rate={required_rate:.2f}x")
        
        with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tmp:
            adjusted_path = Path(tmp.name)

        try:
            if abs(required_rate - 1.0) < 0.02:
                cmd = [
                    "ffmpeg", "-v", "error", "-i", str(tts_audio_path),
                    "-ar", str(target_sr), "-ac", "1",
                    "-c:a", "pcm_s16le", "-y", str(adjusted_path)
                ]
                result = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
                if result.returncode != 0:
                    raise RuntimeError(f"Audio normalization failed: {result.stderr}")
            elif not self._apply_atempo_filter(tts_audio_path, adjusted_path, required_rate):
                raise RuntimeError("atempo filter failed")

            if not self._trim_or_pad_audio(adjusted_path, output_path, video_duration):
                raise RuntimeError("Could not match translated audio to video duration")
        finally:
            adjusted_path.unlink(missing_ok=True)

        final_duration = self._get_audio_duration(output_path)
        
        return {
            "output_path": str(output_path),
            "duration": final_duration,
            "target_duration": video_duration,
            "rate_applied": required_rate,
            "duration_match": abs(final_duration - video_duration) < 0.1
        }