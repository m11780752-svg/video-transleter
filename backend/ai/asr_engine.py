"""Automatic Speech Recognition engine using OpenAI Whisper.

Handles:
- Speech-to-text transcription
- Automatic language detection
- Long audio chunking
- Language identification
- Timestamp extraction
"""

import logging
import torch
from pathlib import Path
from typing import Dict, List, Optional, Any

logger = logging.getLogger(__name__)


class ASREngine:
    """Speech-to-Text engine using OpenAI Whisper."""
    
    def __init__(self, model_name: str = "large-v3", device: str = "auto"):
        self.model_name = model_name
        self.manager = None  # Will be set externally
        self.device = device
        self.model = None
    
    def set_manager(self, manager):
        """Set the ModelManager instance."""
        self.manager = manager
    
    def load(self) -> "ASREngine":
        """Load the Whisper model."""
        if self.model is not None:
            logger.info("Whisper model already loaded")
            return self
        
        logger.info(f"Loading Whisper model '{self.model_name}' on device {self.device}")
        
        try:
            import whisper
            
            # Map device
            device = "cuda" if self.device == "cuda" else "cpu"
            self.model = whisper.load_model(self.model_name, device=device)
            logger.info(f"Whisper model loaded successfully on {device}")
            
        except ImportError:
            logger.error("whisper not installed.")
            raise ImportError(
                "whisper is required. Install with: pip install openai-whisper"
            )
        except Exception as e:
            logger.error(f"Failed to load Whisper model: {e}")
            raise
        
        return self
    
    def transcribe(
        self, 
        audio_path: Path, 
        language: Optional[str] = None,
        without_timestamps: bool = False,
        beam_size: int = 5,
    ) -> Dict[str, Any]:
        """Transcribe audio file to text.
        
        Args:
            audio_path: Path to audio file
            language: Language code (None for auto-detection)
            without_timestamps: If True, return only text without timestamps
            beam_size: Beam size for decoding (not used in whisper, kept for compatibility)
            
        Returns:
            Dict with 'text', 'language', 'segments', and optional 'words'
        """
        if self.model is None:
            self.load()
        
        logger.info(f"Transcribing {audio_path} with language={language}")
        
        try:
            # Prepare options
            options = {}
            if language:
                options["language"] = language
            if without_timestamps:
                options["without_timestamps"] = True
            
            result = self.model.transcribe(str(audio_path), **options)
            
            # Collect segments
            segment_list = []
            full_text_parts = []
            
            for segment in result.get("segments", []):
                segment_list.append({
                    "id": segment.get("id", 0),
                    "start": segment.get("start", 0),
                    "end": segment.get("end", 0),
                    "text": segment.get("text", "").strip(),
                })
                full_text_parts.append(segment.get("text", "").strip())
            
            output = {
                "text": " ".join(full_text_parts),
                "language": result.get("language", "en"),
                "segments": segment_list,
            }
            
            logger.info(f"Transcription complete: language={output['language']}, "
                       f"segments={len(segment_list)}")
            
            return output
            
        except Exception as e:
            logger.error(f"Transcription failed for {audio_path}: {e}")
            raise
    
    def detect_language(self, audio_path: Path) -> Dict[str, Any]:
        """Detect the language of an audio file.
        
        Returns:
            Dict with 'language' and 'probabilities'
        """
        if self.model is None:
            self.load()
        
        logger.info(f"Detecting language for {audio_path}")
        
        try:
            # Use transcribe with no timestamps to detect language
            result = self.model.transcribe(str(audio_path), without_timestamps=True)
            
            output = {
                "language": result.get("language", "en"),
            }
            
            logger.info(f"Detected language: {output['language']}")
            return output
            
        except Exception as e:
            logger.error(f"Language detection failed: {e}")
            raise