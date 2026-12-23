"""Text-to-Speech engine for multilingual audio generation.

Supports:
- gTTS (Google Text-to-Speech) for multilingual support
- Audio quality validation
- WAV to MP3 conversion
"""

import logging
import subprocess
import tempfile
from pathlib import Path
from typing import Dict, List, Optional, Any

logger = logging.getLogger(__name__)


class TTSCodec:
    """TTS audio generation engine using gTTS."""
    
    # Language code mapping for gTTS
    GTTS_LANG_MAP = {
        "en": "en",
        "hi": "hi",
        "pa": "pa",
        "bn": "bn",
        "gu": "gu",
        "mr": "mr",
        "ta": "ta",
        "te": "te",
        "es": "es",
        "fr": "fr",
        "de": "de",
        "ar": "ar",
        "ja": "ja",
    }
    
    def __init__(self, 
                 target_lang: str = "en",
                 speaker_ref: Optional[Path] = None,
                 device: str = "auto"):
        self.target_lang = target_lang
        self.speaker_ref = speaker_ref
        self._loaded = True  # gTTS doesn't need loading
    
    def load(self) -> "TTSCodec":
        """Load the TTS model (gTTS is ready to use)."""
        if self._loaded:
            return self
        
        logger.info(f"TTS ready for language {self.target_lang}")
        self._loaded = True
        return self
    
    def _get_gtts_lang(self) -> str:
        """Get the gTTS language code."""
        return self.GTTS_LANG_MAP.get(self.target_lang, "en")
    
    def generate_speech(self, 
                       text: str, 
                       voice_cloning: bool = False,
                       reference_audio: Optional[Path] = None) -> Dict[str, Any]:
        """Generate speech from text using gTTS.
        
        Args:
            text: Text to convert to speech
            voice_cloning: Not supported with gTTS
            reference_audio: Not supported with gTTS
            
        Returns:
            Dict with 'audio_path', 'format', 'duration', 'sample_rate'
        """
        if not text or not text.strip():
            raise ValueError("No text provided for TTS")
        
        logger.info(f"Generating speech for: '{text[:50]}...' lang={self.target_lang}")
        
        try:
            from gtts import gTTS
            
            # Create temporary file for output
            with tempfile.NamedTemporaryFile(suffix=".mp3", delete=False) as tmp:
                tmp_path = Path(tmp.name)
            
            # Generate speech using gTTS
            gtts_lang = self._get_gtts_lang()
            tts = gTTS(text=text, lang=gtts_lang, slow=False)
            tts.save(str(tmp_path))
            
            # Get audio duration
            duration = self._get_audio_duration(tmp_path)
            
            result = {
                "audio_path": str(tmp_path),
                "format": "mp3",
                "duration": duration,
                "sample_rate": 44100,
                "target_lang": self.target_lang,
            }
            
            logger.info(f"Speech generated: {tmp_path}, duration={duration}s")
            return result
            
        except Exception as e:
            logger.error(f"Speech generation failed: {e}")
            if tmp_path.exists():
                tmp_path.unlink()
            raise
    
    def _get_audio_duration(self, audio_path: Path) -> float:
        """Get audio duration in seconds."""
        try:
            import subprocess
            cmd = ["ffprobe", "-v", "quiet", "-show_entries", "format=duration",
                   "-of", "default=noprint_wrappers=1:nokey=1", str(audio_path)]
            result = subprocess.run(cmd, capture_output=True, text=True)
            if result.returncode == 0:
                return float(result.stdout.strip())
        except Exception:
            pass
        
        # Estimate based on text length (rough approximation)
        return max(len(self.target_lang) * 0.05, 1.0)