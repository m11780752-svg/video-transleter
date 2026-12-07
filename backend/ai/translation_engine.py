"""Translation engine for multilingual text translation.

Supports:
- Indic language pairs via ai4bharat/IndicTrans2
- Multilingual translation via mBART50 or similar
- Sentence-by-segment translation
- Preservation of meaning and punctuation
"""

import logging
from pathlib import Path
from typing import Dict, List, Optional, Any

from ai.Model_manager import ModelManager  # Add this import

logger = logging.getLogger(__name__)


class TranslationEngine:
    """Multilingual translation engine."""
    
    def __init__(self, 
                 source_lang: str = "en", 
                 target_lang: str = "hi",
                 model_name: Optional[str] = None):
        self.source_lang = source_lang
        self.target_lang = target_lang
        self.manager = ModelManager.get_instance()
        
        # Determine model based on language pairs
        if model_name:
            self.model_name = model_name
        elif self._is_indic_language(target_lang) and self._is_indic_language(source_lang):
            self.model_name = "ai4bharat/indictrans2-indic-indic-1B"
        else:
            # Default to mBART or similar multilingual model
            self.model_name = "facebook/mbart-50-many-to-many-mmt"
    
    def _is_indic_language(self, lang_code: str) -> bool:
        """Check if a language code is an Indian language."""
        indic_langs = {"en", "hi", "pa", "bn", "gu", "mr", "ta", "te"}
        return lang_code.lower() in indic_langs
    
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
            from transformers import AutoTokenizer, AutoModelForSeq2SeqLM
            
            tokenizer = AutoTokenizer.from_pretrained(self.model_name)
            model = AutoModelForSeq2SeqLM.from_pretrained(self.model_name)
            
            # For mBART, we need to set the target language token
            # For IndicTrans2, we use specific language codes
            
            inputs = tokenizer(text, return_tensors="pt", truncation=True, max_length=512)
            
            # Move to device
            device = self.manager.device
            tokenizer = tokenizer.to(device)
            model = model.to(device)
            
            # Generate translation
            generated_tokens = model.generate(
                **inputs,
                forced_bos_token_id=tokenizer.lang_code_to_id.get(
                    self.target_lang, tokenizer.eos_token_id
                ),
                max_length=512,
            )
            
            translated = tokenizer.batch_decode(
                generated_tokens, skip_special_tokens=True
            )[0]
            
            # Clean up
            import gc
            del model, tokenizer, generated_tokens
            gc.collect()
            if torch.cuda.is_available():
                torch.cuda.empty_cache()
            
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
        # Simple fallback - in production, this would use a different model
        # For now, return the original text with a note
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