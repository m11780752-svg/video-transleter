"""Translation engine for multilingual text translation.

Supports:
- Multilingual translation via mBART50
- Sentence-by-segment translation
- Preservation of meaning and punctuation
"""

import logging
import torch
from pathlib import Path
from typing import Dict, List, Optional, Any

logger = logging.getLogger(__name__)


class TranslationEngine:
    """Multilingual translation engine using mBART50."""
    
    # Language code mapping for mBART50
    MBART_LANG_MAP = {
        "en": "en_XX",
        "hi": "hi_IN",
        "bn": "bn_IN",
        "gu": "gu_IN",
        "mr": "mr_IN",
        "ta": "ta_IN",
        "te": "te_IN",
        "es": "es_XX",
        "fr": "fr_XX",
        "de": "de_DE",
        "ar": "ar_AR",
        "ja": "ja_XX",
        "pa": "pa_IN",  # Not in mBART50, fallback to hi_IN
        "zh": "zh_CN",  # Added: Chinese (Mandarin)
    }
    
    def __init__(self, 
                 source_lang: str = "en", 
                 target_lang: str = "hi",
                 model_name: Optional[str] = None):
        self.source_lang = source_lang
        self.target_lang = target_lang
        
        # Use mBART50 which is publicly available
        if model_name:
            self.model_name = model_name
        else:
            self.model_name = "facebook/mbart-large-50-many-to-many-mmt"
        
        self._model = None
        self._tokenizer = None
    
    def _get_mbart_lang(self, lang_code: str) -> str:
        """Get mBART50 language code."""
        return self.MBART_LANG_MAP.get(lang_code, "en_XX")
    
    def _load_model(self):
        """Load the mBART50 model."""
        if self._model is not None:
            return
        
        logger.info(f"Loading translation model {self.model_name}")
        
        try:
            from transformers import MBartForConditionalGeneration, MBart50TokenizerFast
            
            self._tokenizer = MBart50TokenizerFast.from_pretrained(self.model_name)
            self._model = MBartForConditionalGeneration.from_pretrained(self.model_name)
            
            # Move to device
            device = "cuda" if torch.cuda.is_available() else "cpu"
            self._model = self._model.to(device)
            
            logger.info(f"Translation model loaded on {device}")
            
        except ImportError:
            logger.error("transformers not available")
            raise
        except Exception as e:
            logger.error(f"Failed to load translation model: {e}")
            raise
    
    def translate(self, text: str, segment_id: int = 0) -> str:
        """Translate a single text segment.
        
        Args:
            text: Text to translate
            segment_id: Segment index for logging
            
        Returns:
            Translated text
        """
        if not text or not text.strip():
            return text
        
        logger.info(f"Translating segment {segment_id}: '{text[:50]}...' "
                   f"{self.source_lang} -> {self.target_lang}")
        
        try:
            self._load_model()
            
            # Get mBART language codes
            src_lang = self._get_mbart_lang(self.source_lang)
            tgt_lang = self._get_mbart_lang(self.target_lang)
            
            # Set source language
            self._tokenizer.src_lang = src_lang
            
            # Tokenize
            inputs = self._tokenizer(text, return_tensors="pt", truncation=True, max_length=512)
            
            # Move to device
            device = next(self._model.parameters()).device
            inputs = {k: v.to(device) for k, v in inputs.items()}
            
            # Generate translation
            generated_tokens = self._model.generate(
                **inputs,
                forced_bos_token_id=self._tokenizer.lang_code_to_id[tgt_lang],
                max_length=512,
            )
            
            translated = self._tokenizer.batch_decode(
                generated_tokens, skip_special_tokens=True
            )[0]
            
            logger.info(f"Translation complete: '{translated[:50]}...'")
            return translated
            
        except ImportError:
            logger.warning("transformers not fully available, using fallback translation")
            return self._fallback_translate(text)
        except Exception as e:
            logger.error(f"Translation failed: {e}")
            return self._fallback_translate(text)
    
    def _fallback_translate(self, text: str) -> str:
        """Fallback translation method."""
        logger.warning("Using fallback translation method")
        return text
    
    def translate_segments(self, segments: List[Dict[str, Any]]) -> Dict[str, List[str]]:
        """Translate multiple transcript segments.
        
        Args:
            segments: List of segment dicts with 'text' and 'start' keys
            
        Returns:
            Dict mapping language code to list of translated segments
        """
        translated = {}
        
        for i, segment in enumerate(segments):
            text = segment.get("text", "").strip()
            if not text:
                continue
            
            translated_text = self.translate(text, segment_id=i)
            
            if self.target_lang not in translated:
                translated[self.target_lang] = []
            translated[self.target_lang].append({
                "index": i,
                "start": segment.get("start", 0),
                "text": translated_text,
            })
        
        return translated