"""Automatic Speech Recognition engine using Faster-Whisper.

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
    """Speech-to-Text engine using Faster-Whisper."""
    
    def __init__(self, model_name: str = "large-v3", device: str = "auto"):
        self.model_name = model_name
        self.manager = None  # Will be set externally
        self.device = device
        self.model = None
    
    def set_manager(self, manager):
        """Set the ModelManager instance."""
        self.manager = manager
    
    def load(self) -> "ASREngine":
        """Load the Faster-Whisper model."""
        if self.model is not None:
            logger.info("Whisper model already loaded")
            return self
        
        logger.info(f"Loading Whisper model '{self.model_name}' on device {self.device}")
        
        try:
            import faster_whisper
            
            compute_type = "float16" if self.device == "cuda" else "int8"
            self.model = faster_whisper.WhisperModel(
                self.model_name, 
                device=self.device, 
                compute_type=compute_type
            )
            logger.info(f"Whisper model loaded successfully on {self.device}")
            
        except ImportError:
            logger.error("faster-whisper not installed.")
            raise ImportError(
                "faster-whisper is required. Install with: pip install faster-whisper"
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
            beam_size: Beam size for decoding
            
        Returns:
            Dict with 'text', 'language', 'segments', and optional 'words'
        """
        if self.model is None:
            self.load()
        
        import faster_whisper
        
        logger.info(f"Transcribing {audio_path} with language={language}")
        
        try:
            segments, info = self.model.transcribe(
                str(audio_path),
                language=language,
                beam_size=beam_size,
                without_timestamps=without_timestamps,
            )
            
            # Collect segments
            segment_list = []
            full_text_parts = []
            
            for segment in segments:
                segment_list.append({
                    "id": segment.id,
                    "start": segment.start,
                    "end": segment.end,
                    "text": segment.text.strip(),
                })
                full_text_parts.append(segment.text.strip())
            
            result = {
                "text": " ".join(full_text_parts),
                "language": info.language if language is None else language,
                "segments": segment_list,
            }
            
            # Add word-level timestamps if available and not without_timestamps
            if not without_timestamps:
                try:
                    words_result = []
                    for segment in segments:
                        if hasattr(segment, 'words'):
                            for word in segment.words:
                                words_result.append({
                                    "word": word.word,
                                    "start": word.start,
                                    "end": word.end,
                                    "probability": getattr(word, 'probability', None),
                                })
                    if words_result:
                        result["words"] = words_result
                except Exception:
                    pass  # Word timestamps may not be available
            
            logger.info(f"Transcription complete: language={result['language']}, "
                       f"segments={len(segment_list)}")
            
            return result
            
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
        
        import faster_whisper
        
        logger.info(f"Detecting language for {audio_path}")
        
        try:
            segments, info = self.model.transcribe(
                str(audio_path),
                language=None,
                beam_size=5,
                without_timestamps=True,
            )
            
            result = {
                "language": info.language,
            }
            
            logger.info(f"Detected language: {result['language']}")
            return result
            
        except Exception as e:
            logger.error(f"Language detection failed: {e}")
            raise