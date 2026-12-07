"""Model manager for AI model loading and caching."""

import logging
import torch
from pathlib import Path
from typing import Dict, Optional, Any

logger = logging.getLogger(__name__)


class ModelManager:
    """Manages AI model loading and caching."""
    
    _instance: Optional["ModelManager"] = None
    _loaded_models: Dict[str, Any] = {}
    
    def __new__(cls) -> "ModelManager":
        if cls._instance is None:
            cls._instance = super().__new__(cls)
            cls._instance._models = {}
            cls._instance._device = "cpu"
        return cls._instance
    
    @classmethod
    def get_instance(cls) -> "ModelManager":
        if cls._instance is None:
            cls()
        return cls._instance
    
    @staticmethod
    def detect_device() -> str:
        """Automatically detect the best available device."""
        import torch
        if torch.cuda.is_available():
            logger.info(f"NVIDIA GPU detected")
            return "cuda"
        logger.info("Using CPU for model inference")
        return "cpu"
    
    @property
    def device(self) -> str:
        if self._device == "auto":
            self._device = self.detect_device()
        return self._device
    
    def get_device(self) -> str:
        return self.device
    
    def is_cuda_available(self) -> bool:
        import torch
        return torch.cuda.is_available()
    
    def is_cpu(self) -> bool:
        return self.device == "cpu"
    
    def load_model(self, model_name: str, model_type: str, **kwargs) -> Any:
        """Load a model with caching."""
        cache_key = f"{model_type}:{model_name}"
        
        if cache_key in self._loaded_models:
            logger.info(f"Returning cached model: {model_name}")
            return self._loaded_models[cache_key]
        
        logger.info(f"Loading model: {model_name} (type: {model_type}, device: {self.device})")
        
        try:
            if model_type == "asr":
                from transformers import WhisperForConditionalGeneration, WhisperProcessor
                model = WhisperForConditionalGeneration.from_pretrained(model_name)
                processor = WhisperProcessor.from_pretrained(model_name)
                model = model.to(self.device)
            elif model_type == "translation":
                from transformers import AutoModelForSeq2SeqLM, AutoTokenizer
                tokenizer = AutoTokenizer.from_pretrained(model_name)
                model = AutoModelForSeq2SeqLM.from_pretrained(model_name)
                model = model.to(self.device)
            elif model_type == "tts":
                # Placeholder for TTS model loading
                pass
            else:
                raise ValueError(f"Unknown model type: {model_type}")
            
            self._loaded_models[cache_key] = {"model": model, "processor": processor if model_type == "asr" else None, "device": self.device}
            logger.info(f"Model loaded and cached: {model_name}")
            return self._loaded_models[cache_key]
            
        except Exception as e:
            logger.error(f"Failed to load model {model_name}: {e}")
            if cache_key in self._loaded_models:
                del self._loaded_models[cache_key]
            raise
    
    @staticmethod
    def get_model_status() -> Dict[str, Any]:
        """Get status of all models without loading them."""
        import torch
        return {
            "device": ModelManager.get_instance().device,
            "cuda_available": torch.cuda.is_available(),
            "loaded_count": len(ModelManager.get_instance()._loaded_models),
        }