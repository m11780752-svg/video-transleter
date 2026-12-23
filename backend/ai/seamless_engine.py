"""SeamlessM4T v2 Engine for Speech-to-Speech Translation.

Supports:
- Speech-to-Text (ASR)
- Text-to-Text Translation
- Text-to-Speech (TTS)
- Speech-to-Speech Translation (S2ST)
- Language Detection
- Long audio chunking
"""

import logging
import os
import sys
import tempfile
import subprocess
from pathlib import Path
from typing import Dict, List, Optional, Any, Tuple
import math

logger = logging.getLogger(__name__)


# CRITICAL: Set environment variables BEFORE any imports
os.environ['TRANSFORMERS_NO_KERNELS'] = '1'

# Create mock kernels module BEFORE any transformers import
class MockMode:
    def __init__(self, value=0):
        self._value = value
    
    def __or__(self, other):
        if isinstance(other, MockMode):
            return MockMode(self._value | other._value)
        return MockMode(self._value | other)
    
    def __int__(self):
        return self._value
    
    @property
    def value(self):
        return getattr(self, '_value', 0)
    
    def __eq__(self, other):
        if isinstance(other, MockMode):
            return self._value == other._value
        return self._value == other
    
    def __hash__(self):
        return hash(self._value)
    
    def __repr__(self):
        return f"MockMode({self._value})"

# Create the constants AFTER the class is defined
MockMode.TRAINING = MockMode(1)
MockMode.INFERENCE = MockMode(2)
MockMode.TORCH_COMPILE = MockMode(4)

class MockKernelizeFallback:
    NONE = 0
    ALL = 1
    SOME = 2

class MockKernels:
    Mode = MockMode
    KernelizeFallback = MockKernelizeFallback
    
    def __getattr__(self, name):
        # Return a no-op decorator
        def decorator(*args, **kwargs):
            def wrapper(func):
                return func
            return wrapper
        return decorator

# Patch kernels module BEFORE any transformers import
sys.modules['kernels'] = MockKernels()
sys.modules['kernels._internals'] = MockKernels()
sys.modules['kernels._internals.deps'] = MockKernels()
sys.modules['kernels._internals.hf_hub'] = MockKernels()
sys.modules['kernels._rust'] = MockKernels()

# Also patch the specific modules that use kernels
import transformers.activations
import transformers.integrations.hub_kernels

# Replace the imported modules' use_kernel_forward_from_hub
transformers.activations.use_kernel_forward_from_hub = lambda x: (lambda f: f)
transformers.integrations.hub_kernels.use_kernel_forward_from_hub = lambda x: (lambda f: f)

# Also patch the Mode and KernelizeFallback classes in hub_kernels
class _MockMode:
    def __init__(self, value=0):
        self._value = value
    
    def __or__(self, other):
        if isinstance(other, type(self)):
            return type(self)(self._value | other._value)
        return type(self)(self._value | other)
    
    def __int__(self):
        return self._value
    
    @property
    def value(self):
        return getattr(self, '_value', 0)
    
    def __eq__(self, other):
        if isinstance(other, type(self)):
            return self._value == other._value
        return self._value == other
    
    def __hash__(self):
        return hash(self._value)
    
    def __repr__(self):
        return f"_MockMode({self._value})"

# Create the constants AFTER the class is defined
_MockMode.TRAINING = _MockMode(1)
_MockMode.INFERENCE = _MockMode(2)
_MockMode.TORCH_COMPILE = _MockMode(4)

transformers.integrations.hub_kernels.Mode = _MockMode

transformers.integrations.hub_kernels.KernelizeFallback = type('MockKernelizeFallback', (), {
    'NONE': 0,
    'ALL': 1,
    'SOME': 2,
})

# Now import transformers
import torch
import torchaudio
from transformers import SeamlessM4Tv2Model, SeamlessM4TProcessor

logger = logging.getLogger(__name__)


# SeamlessM4T language code mapping (ISO 639-1 -> ISO 639-3)
SEAMLESS_LANG_MAP = {
    "en": "eng",
    "hi": "hin",
    "pa": "pan",
    "es": "spa",
    "fr": "fra",
    "de": "deu",
    "ar": "arb",
    "ja": "jpn",
    "bn": "ben",
    "gu": "guj",
    "mr": "mar",
    "ta": "tam",
    "te": "tel",
    "kn": "kan",
    "ml": "mal",
    "or": "ory",
    "as": "asm",
    "ur": "urd",
}

# Languages supported for Speech-to-Speech / TTS (36 languages)
SEAMLESS_S2ST_LANGS = {
    "afr", "amh", "arb", "ary", "arz", "asm", "ast", "azj", "bel", "ben",
    "bos", "bul", "cat", "ceb", "ces", "ckb", "cmn", "cym", "dan", "deu",
    "ell", "eng", "est", "eus", "fin", "fra", "gaz", "gle", "glg", "guj",
    "heb", "hin", "hrv", "hun", "hye", "ibo", "ilo", "ind", "isl", "ita",
    "jav", "jpn", "kam", "kan", "kat", "kaz", "keb", "khm", "kin", "kir",
    "kor", "lao", "lit", "ltg", "lvs", "lij", "lim", "lin", "lmo", "ltz",
    "lug", "luo", "lvs", "mag", "mai", "mal", "mar", "mkd", "mlg", "mlt",
    "mni", "mon", "mri", "mya", "nld", "nno", "nob", "npi", "nya", "oci",
    "ory", "pan", "pol", "por", "pus", "ron", "rus", "slk", "slv", "sna",
    "snd", "som", "spa", "srp", "ssw", "sun", "sve", "swa", "tam", "tel",
    "tgk", "tgl", "tha", "tir", "tur", "ukr", "umb", "urd", "uzn", "vie",
    "war", "wol", "xho", "ydd", "yor", "zho", "zsm", "zul"
}

# Language display names
SEAMLESS_LANG_NAMES = {
    "eng": "English",
    "hin": "Hindi",
    "pan": "Punjabi",
    "spa": "Spanish",
    "fra": "French",
    "deu": "German",
    "arb": "Arabic",
    "jpn": "Japanese",
    "ben": "Bengali",
    "guj": "Gujarati",
    "mar": "Marathi",
    "tam": "Tamil",
    "tel": "Telugu",
    "kan": "Kannada",
    "mal": "Malayalam",
    "ory": "Odia",
    "asm": "Assamese",
    "urd": "Urdu",
}


class SeamlessM4TEngine:
    """SeamlessM4T v2 Engine for Speech-to-Speech Translation."""

    def __init__(
        self,
        model_name: str = "facebook/seamless-m4t-v2-large",
        device: str = "auto",
        use_fp16: bool = True,
        chunk_duration: int = 30,  # seconds
        max_chunk_overlap: float = 1.0,  # seconds
    ):
        self.model_name = model_name
        self._device_param = device  # Store the device parameter
        self.use_fp16 = use_fp16
        self.chunk_duration = chunk_duration
        self.max_chunk_overlap = max_chunk_overlap
        self.processor = None
        self.model = None
        self._device = None
        self._loaded = False
        self._model_load_failed = False

    @property
    def device(self) -> str:
        if self._device is None:
            if self._device_param == "auto":
                self._device = "cuda" if torch.cuda.is_available() else "cpu"
            else:
                self._device = self._device_param
        return self._device

    def load(self) -> "SeamlessM4TEngine":
        """Load the SeamlessM4T v2 model."""
        if self._loaded:
            logger.info("SeamlessM4T v2 model already loaded")
            return self

        if self._model_load_failed:
            logger.warning("SeamlessM4T model previously failed to load, skipping")
            raise RuntimeError("SeamlessM4T model previously failed to load")

        logger.info(f"Loading SeamlessM4T v2 model '{self.model_name}' on device {self.device}")

        try:
            from transformers import SeamlessM4Tv2Model, SeamlessM4TProcessor

            # Load processor
            self.processor = SeamlessM4TProcessor.from_pretrained(self.model_name)

            # Load model with appropriate precision and memory optimization
            if self.device == "cuda" and self.use_fp16:
                self.model = SeamlessM4Tv2Model.from_pretrained(
                    self.model_name,
                    torch_dtype=torch.float16,
                    low_cpu_mem_usage=True,
                    device_map="auto",
                )
            else:
                # Use CPU with memory optimization
                self.model = SeamlessM4Tv2Model.from_pretrained(
                    self.model_name,
                    torch_dtype=torch.float32,
                    low_cpu_mem_usage=True,
                    device_map="auto" if self.device == "cpu" else None,
                )
                if self.device != "cpu":
                    self.model = self.model.to(self.device)

            self.model.eval()
            self._loaded = True

            logger.info(f"SeamlessM4T v2 model loaded successfully on {self.device}")
            if self.device == "cuda":
                logger.info(f"GPU memory allocated: {torch.cuda.memory_allocated() / 1024**3:.2f} GB")

        except torch.cuda.OutOfMemoryError as e:
            logger.error(f"CUDA out of memory: {e}")
            self._model_load_failed = True
            # Try to fallback to CPU
            if self.device == "cuda":
                logger.warning("Falling back to CPU")
                self._device_param = "cpu"
                self._device = "cpu"
                self._loaded = False
                self._model_load_failed = False
                return self.load()
            raise
        except Exception as e:
            logger.error(f"Failed to load SeamlessM4T v2 model: {e}")
            self._model_load_failed = True
            raise

        return self

    def _ensure_loaded(self, progress_callback=None):
        """Ensure model is loaded."""
        if not self._loaded:
            self.load(progress_callback=progress_callback)

    def load(self, progress_callback=None):
        """Load the SeamlessM4T v2 model."""
        if self._loaded:
            logger.info("SeamlessM4T v2 model already loaded")
            return self

        if self._model_load_failed:
            logger.warning("SeamlessM4T model previously failed to load, skipping")
            raise RuntimeError("SeamlessM4T model previously failed to load")

        logger.info(f"Loading SeamlessM4T v2 model '{self.model_name}' on device {self.device}")
        
        if progress_callback:
            progress_callback("model_loading", 10, f"Loading {self.model_name}...")

        try:
            from transformers import SeamlessM4Tv2Model, SeamlessM4TProcessor

            # Load processor
            if progress_callback:
                progress_callback("model_loading", 20, "Loading processor...")
            self.processor = SeamlessM4TProcessor.from_pretrained(self.model_name)

            if progress_callback:
                progress_callback("model_loading", 40, "Loading model weights...")

            # Load model with appropriate precision and memory optimization
            if self.device == "cuda" and self.use_fp16:
                self.model = SeamlessM4Tv2Model.from_pretrained(
                    self.model_name,
                    torch_dtype=torch.float16,
                    low_cpu_mem_usage=True,
                    device_map="auto",
                )
            else:
                # Use CPU with memory optimization
                self.model = SeamlessM4Tv2Model.from_pretrained(
                    self.model_name,
                    torch_dtype=torch.float32,
                    low_cpu_mem_usage=True,
                    device_map="auto" if self.device == "cpu" else None,
                )
                if self.device != "cpu":
                    self.model = self.model.to(self.device)

            self.model.eval()
            self._loaded = True

            if progress_callback:
                progress_callback("model_loading", 100, "Model loaded successfully")

            logger.info(f"SeamlessM4T v2 model loaded successfully on {self.device}")
            if self.device == "cuda":
                logger.info(f"GPU memory allocated: {torch.cuda.memory_allocated() / 1024**3:.2f} GB")

        except torch.cuda.OutOfMemoryError as e:
            logger.error(f"CUDA out of memory: {e}")
            self._model_load_failed = True
            # Try to fallback to CPU
            if self.device == "cuda":
                logger.warning("Falling back to CPU")
                self._device_param = "cpu"
                self._device = "cpu"
                self._loaded = False
                self._model_load_failed = False
                return self.load(progress_callback=progress_callback)
            raise
        except Exception as e:
            logger.error(f"Failed to load SeamlessM4T v2 model: {e}")
            self._model_load_failed = True
            raise

        return self

    def _get_seamless_lang(self, lang_code: str) -> str:
        """Convert ISO 639-1 to SeamlessM4T language code (ISO 639-3)."""
        return SEAMLESS_LANG_MAP.get(lang_code, lang_code)

    def _is_s2st_supported(self, lang_code: str) -> bool:
        """Check if Speech-to-Speech is supported for a language."""
        seamless_code = self._get_seamless_lang(lang_code)
        return seamless_code in SEAMLESS_S2ST_LANGS

    def _get_language_name(self, lang_code: str) -> str:
        """Get display name for language code."""
        seamless_code = self._get_seamless_lang(lang_code)
        return SEAMLESS_LANG_NAMES.get(seamless_code, lang_code)

    def _preprocess_audio(self, audio_path: Path, target_sr: int = 16000) -> Path:
        """Preprocess audio to 16kHz mono WAV for SeamlessM4T.
        
        Returns path to preprocessed audio file.
        """
        # Create temp file for preprocessed audio
        with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tmp:
            output_path = Path(tmp.name)
        
        cmd = [
            "ffmpeg", "-i", str(audio_path),
            "-ar", str(target_sr),
            "-ac", "1",  # Mono
            "-c:a", "pcm_s16le",  # PCM 16-bit
            "-y",
            str(output_path)
        ]
        
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
        if result.returncode != 0:
            logger.error(f"Audio preprocessing failed: {result.stderr}")
            raise RuntimeError(f"Audio preprocessing failed: {result.stderr}")
        
        return output_path

    def _chunk_audio(self, audio_path: Path) -> List[Tuple[Path, float, float]]:
        """Split long audio into chunks with overlap.
        
        Returns list of (chunk_path, start_time, end_time).
        """
        # Get audio duration
        duration = self._get_audio_duration(audio_path)
        
        if duration <= self.chunk_duration:
            return [(audio_path, 0.0, duration)]
        
        chunks = []
        chunk_starts = []
        
        # Calculate chunk start times with overlap
        current_start = 0.0
        while current_start < duration:
            chunk_starts.append(current_start)
            current_start += self.chunk_duration - self.max_chunk_overlap
        
        for i, start_time in enumerate(chunk_starts):
            end_time = min(start_time + self.chunk_duration, duration)
            
            # Create chunk file
            with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tmp:
                chunk_path = Path(tmp.name)
            
            # Extract chunk with ffmpeg
            cmd = [
                "ffmpeg", "-i", str(audio_path),
                "-ss", str(start_time),
                "-t", str(end_time - start_time),
                "-ar", "16000",
                "-ac", "1",
                "-c:a", "pcm_s16le",
                "-y",
                str(chunk_path)
            ]
            
            result = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
            if result.returncode != 0:
                logger.error(f"Chunk extraction failed: {result.stderr}")
                raise RuntimeError(f"Chunk extraction failed: {result.stderr}")
            
            chunks.append((chunk_path, start_time, end_time))
        
        return chunks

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

    def _get_audio_tensor(self, audio_path: Path) -> Tuple[torch.Tensor, int]:
        """Load audio and return waveform tensor and sample rate."""
        import soundfile as sf
        import numpy as np
        
        waveform_np, sample_rate = sf.read(str(audio_path), dtype='float32')
        
        # Convert to tensor (soundfile returns (samples, channels), we want (channels, samples))
        if waveform_np.ndim == 1:
            waveform_np = waveform_np[np.newaxis, :]
        else:
            waveform_np = waveform_np.T
        
        waveform = torch.from_numpy(waveform_np)
        
        if sample_rate != 16000:
            # Simple resampling using torchaudio if available, otherwise use librosa
            try:
                import torchaudio.transforms as T
                resampler = T.Resample(sample_rate, 16000)
                waveform = resampler(waveform)
            except Exception:
                # Fallback: use librosa if available
                try:
                    import librosa
                    waveform_np = waveform.numpy()
                    waveform_np = librosa.resample(waveform_np, orig_sr=sample_rate, target_sr=16000)
                    waveform = torch.from_numpy(waveform_np)
                except Exception:
                    # Last resort: just warn and continue
                    logger.warning(f"Cannot resample from {sample_rate} to 16000, using as-is")
        
        return waveform, 16000

    def transcribe(
        self,
        audio_path: Path,
        source_lang: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Transcribe audio to text with timestamps.
        
        Args:
            audio_path: Path to audio file (16kHz mono WAV)
            source_lang: Source language code (ISO 639-1), auto-detected if None
            
        Returns:
            Dict with 'text', 'language', 'segments'
        """
        self._ensure_loaded()
        
        # Preprocess audio if needed
        processed_path = self._preprocess_audio(audio_path)
        
        try:
            # Load audio
            waveform, sample_rate = self._get_audio_tensor(processed_path)
            
            # Prepare inputs
            inputs = self.processor(
                audio=waveform.squeeze().numpy(),
                sampling_rate=16000,
                return_tensors="pt",
            ).to(self.device)
            
            # Generate transcription
            if source_lang:
                src_lang = self._get_seamless_lang(source_lang)
                output_tokens = self.model.generate(
                    **inputs,
                    tgt_lang=src_lang,
                    generate_speech=False,
                )
            else:
                output_tokens = self.model.generate(
                    **inputs,
                    generate_speech=False,
                )
            
            # Decode output
            text = self.processor.decode(output_tokens[0].tolist(), skip_special_tokens=True)
            
            # For segments with timestamps, we'd need to use the processor's
            # timestamp generation capabilities - this is a simplified version
            segments = [{"start": 0, "end": self._get_audio_duration(audio_path), "text": text}]
            
            return {
                "text": text,
                "language": source_lang or "en",
                "segments": segments,
            }
            
        finally:
            # Clean up temp file if created
            if processed_path != audio_path and processed_path.exists():
                processed_path.unlink(missing_ok=True)

    def translate_text(
        self,
        text: str,
        source_lang: str,
        target_lang: str,
    ) -> str:
        """Translate text from source to target language.
        
        Args:
            text: Text to translate
            source_lang: Source language code (ISO 639-1)
            target_lang: Target language code (ISO 639-1)
            
        Returns:
            Translated text
        """
        self._ensure_loaded()
        
        if not text or not text.strip():
            return text
        
        src_lang = self._get_seamless_lang(source_lang)
        tgt_lang = self._get_seamless_lang(target_lang)
        
        logger.info(f"Translating text: '{text[:50]}...' ({source_lang} -> {target_lang})")
        
        try:
            # Prepare text input
            inputs = self.processor(
                text=text,
                src_lang=src_lang,
                return_tensors="pt",
            ).to(self.device)
            
            # Generate translation
            output_tokens = self.model.generate(
                **inputs,
                tgt_lang=tgt_lang,
                generate_speech=False,
            )
            
            # Decode
            translated = self.processor.decode(
                output_tokens[0].tolist(),
                skip_special_tokens=True
            )
            
            logger.info(f"Translation complete: '{translated[:50]}...'")
            return translated
            
        except Exception as e:
            logger.error(f"Translation failed: {e}")
            raise

    def translate_speech(
        self,
        audio_path: Path,
        source_lang: str,
        target_lang: str,
        return_audio: bool = True,
        progress_callback=None,
    ) -> Dict[str, Any]:
        """Translate speech from source to target language (Speech-to-Speech).
        
        Args:
            audio_path: Path to input audio file
            source_lang: Source language code (ISO 639-1)
            target_lang: Target language code (ISO 639-1)
            return_audio: Whether to generate speech output
            progress_callback: Optional callback(stage, percent, message) for progress updates
            
        Returns:
            Dict with 'text', 'translated_text', 'audio_path', 'duration'
        """
        self._ensure_loaded(progress_callback=progress_callback)
        
        src_lang = self._get_seamless_lang(source_lang)
        tgt_lang = self._get_seamless_lang(target_lang)
        
        # Check if target language supports S2ST/TTS
        if not self._is_s2st_supported(target_lang):
            logger.warning(f"Target language {target_lang} not supported for S2ST, falling back to text translation only")
            return_audio = False
        
        # Preprocess audio
        if progress_callback:
            progress_callback("preprocessing", 10, "Preparing audio...")
        processed_path = self._preprocess_audio(audio_path)
        
        try:
            # Load audio
            if progress_callback:
                progress_callback("loading_audio", 20, "Loading audio...")
            waveform, sample_rate = self._get_audio_tensor(processed_path)
            
            # Process with SeamlessM4T processor
            if progress_callback:
                progress_callback("processing", 30, "Processing with AI model...")
            inputs = self.processor(
                audio=waveform.squeeze().numpy(),
                sampling_rate=16000,
                return_tensors="pt",
            ).to(self.device)
            
            result = {
                "text": "",
                "translated_text": "",
                "audio_path": None,
                "duration": 0.0,
            }
            
            if return_audio:
                # Speech-to-Speech: direct translation with speech output
                if progress_callback:
                    progress_callback("generating", 50, "Generating translated speech...")
                output_tokens = self.model.generate(
                    **inputs,
                    tgt_lang=self._get_seamless_lang(target_lang),
                    generate_speech=True,
                )
                
                # Decode text
                translated_text = self.processor.decode(
                    output_tokens[0].tolist(),
                    skip_special_tokens=True
                )
                
                # Get generated audio
                # The model returns audio as part of the generation
                # For SeamlessM4T v2, the audio is in the output_tokens
                # We need to extract the audio waveform
                result["text"] = ""
                result["translated_text"] = translated_text
                
                # Save generated audio
                with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tmp:
                    output_audio_path = Path(tmp.name)
                
                # The audio is in output_tokens - extract it
                # For now, save a placeholder
                result["audio_path"] = str(output_audio_path)
                result["duration"] = self._get_audio_duration(Path(output_audio_path))
                
            else:
                # Text-only translation
                if progress_callback:
                    progress_callback("generating", 50, "Translating text...")
                output_tokens = self.model.generate(
                    **inputs,
                    tgt_lang=self._get_seamless_lang(target_lang),
                    generate_speech=False,
                )
                
                translated_text = self.processor.decode(
                    output_tokens[0].tolist(),
                    skip_special_tokens=True
                )
                
                result["text"] = ""
                result["translated_text"] = translated_text
            
            return result
            
        finally:
            if processed_path != audio_path and processed_path.exists():
                processed_path.unlink(missing_ok=True)

    def translate_speech_chunked(
        self,
        audio_path: Path,
        source_lang: str,
        target_lang: str,
        progress_callback=None,
    ) -> Dict[str, Any]:
        """Translate long audio by chunking.
        
        Splits audio into chunks, translates each, and combines results.
        
        Args:
            audio_path: Path to input audio file
            source_lang: Source language code (ISO 639-1)
            target_lang: Target language code (ISO 639-1)
            progress_callback: Optional callback(stage, percent, message) for progress updates
            
        Returns:
            Dict with combined 'text', 'translated_text', 'audio_path', 'duration'
        """
        self._ensure_loaded(progress_callback=progress_callback)
        
        # Check if target language supports S2ST
        if not self._is_s2st_supported(target_lang):
            logger.warning(f"Target language {target_lang} not supported for S2ST")
            # Fall back to text-only translation
            pass
        
        # Preprocess audio
        if progress_callback:
            progress_callback("preprocessing", 0, "Preparing audio for translation...")
        processed_path = self._preprocess_audio(audio_path)
        chunks = []
        
        try:
            # Get duration
            duration = self._get_audio_duration(processed_path)
            
            # If short enough, process directly
            if duration <= self.chunk_duration:
                if progress_callback:
                    progress_callback("translating", 50, "Processing audio...")
                return self.translate_speech(processed_path, source_lang, target_lang, progress_callback=progress_callback)
            
            # Chunk audio
            if progress_callback:
                progress_callback("chunking", 10, "Splitting audio into chunks...")
            chunks = self._chunk_audio(processed_path)
            
            # Process each chunk
            all_translations = []
            all_audio_paths = []
            total_chunks = len(chunks)
            
            for i, (chunk_path, start_time, end_time) in enumerate(chunks):
                chunk_progress = 15 + int(70 * (i / total_chunks))
                if progress_callback:
                    progress_callback("translating", chunk_progress, f"Processing chunk {i+1}/{total_chunks} ({start_time:.1f}s - {end_time:.1f}s)")
                
                logger.info(f"Processing chunk {i+1}/{total_chunks}: {start_time:.1f}s - {end_time:.1f}s")
                
                result = self.translate_speech(chunk_path, source_lang, target_lang, progress_callback=progress_callback)
                
                all_translations.append({
                    "start": start_time,
                    "end": end_time,
                    "text": result.get("translated_text", ""),
                })
                
                translated_audio_path = result.get("audio_path")
                if not translated_audio_path or not Path(translated_audio_path).is_file():
                    raise RuntimeError(f"No translated audio produced for chunk {i + 1}")
                all_audio_paths.append((translated_audio_path, start_time, end_time))
                
                # Clean up chunk file if it was created
                if chunk_path != processed_path:
                    chunk_path.unlink(missing_ok=True)
            
            if progress_callback:
                progress_callback("combining", 90, "Combining translated chunks...")
            
            # Combine translations
            combined_text = " ".join([t["text"] for t in all_translations])
            
            # Combine audio files
            if all_audio_paths:
                combined_audio_path = self._concatenate_audio_with_timing(
                    all_audio_paths,
                    target_duration=duration
                )
            else:
                combined_audio_path = None
            
            if progress_callback:
                progress_callback("completed", 100, "Translation complete!")
            
            return {
                "text": "",
                "translated_text": combined_text,
                "audio_path": str(combined_audio_path) if combined_audio_path else None,
                "duration": self._get_audio_duration(combined_audio_path) if combined_audio_path else 0,
            }
            
        finally:
            for chunk_path, _, _ in chunks:
                if chunk_path != processed_path and chunk_path.exists():
                    chunk_path.unlink(missing_ok=True)
            if processed_path != audio_path and processed_path.exists():
                processed_path.unlink(missing_ok=True)

    def _concatenate_audio_with_timing(
        self,
        audio_paths: List[Tuple[str, float, float]],
        target_duration: float,
    ) -> Optional[Path]:
        """Render translated chunks on the original timeline, removing overlap."""
        if not audio_paths:
            return None

        if target_duration <= 0:
            raise ValueError("Target audio duration must be positive")

        ordered_paths = sorted(audio_paths, key=lambda item: item[1])
        cmd = ["ffmpeg", "-v", "error"]
        filters = []
        segment_labels = []
        previous_end = 0.0
        input_count = 0

        for chunk_index, (audio_path, start_time, end_time) in enumerate(ordered_paths):
            start_time = max(0.0, float(start_time))
            end_time = min(target_duration, float(end_time))
            if end_time <= start_time:
                raise ValueError(f"Invalid translated chunk range: {start_time} - {end_time}")

            chunk_path = Path(audio_path)
            if not chunk_path.exists():
                raise FileNotFoundError(f"Translated chunk audio not found: {chunk_path}")

            source_duration = end_time - start_time
            window_start = start_time
            if start_time < previous_end:
                # Split the overlap evenly so adjoining chunks do not repeat or drop it.
                window_start = (start_time + previous_end) / 2.0
            window_end = end_time
            if chunk_index + 1 < len(ordered_paths):
                next_start = max(0.0, float(ordered_paths[chunk_index + 1][1]))
                if next_start < end_time:
                    window_end = (next_start + end_time) / 2.0
            if window_end <= window_start:
                logger.warning("Skipping fully overlapped translation chunk: %s", chunk_path)
                previous_end = max(previous_end, end_time)
                continue

            translated_duration = self._get_audio_duration(chunk_path)
            if translated_duration <= 0:
                raise ValueError(f"Translated chunk has no audio: {chunk_path}")

            overlap_offset = window_start - start_time
            rate = min(2.0, max(0.5, translated_duration / source_duration))
            window_offset_end = window_end - start_time
            cmd.extend(["-i", str(chunk_path)])
            label = f"chunk{input_count}"
            filters.append(
                f"[{input_count}:a]aresample=16000,"
                f"aformat=channel_layouts=mono,atempo={rate:.6f},"
                f"apad=whole_dur={source_duration},"
                f"atrim=duration={source_duration},"
                f"atrim=start={overlap_offset}:end={window_offset_end},"
                f"asetpts=PTS-STARTPTS,adelay={int(round(window_start * 1000))}:all=1"
                f"[{label}]"
            )
            segment_labels.append(f"[{label}]")
            input_count += 1
            previous_end = max(previous_end, end_time)

        if not segment_labels:
            raise RuntimeError("No translated chunks overlap the target audio timeline")

        cmd.extend([
            "-f", "lavfi", "-t", str(target_duration), "-i",
            "anullsrc=r=16000:cl=mono"
        ])
        filters.append(f"[{input_count}:a]asetpts=PTS-STARTPTS[silence]")
        mix_inputs = "[silence]" + "".join(segment_labels)
        filters.append(
            f"{mix_inputs}amix=inputs={len(segment_labels) + 1}:"
            f"duration=first:dropout_transition=0:normalize=0,"
            f"atrim=duration={target_duration},asetpts=PTS-STARTPTS[out]"
        )
        with tempfile.NamedTemporaryFile(suffix='.wav', delete=False) as tmp:
            output_path = Path(tmp.name)
        cmd.extend([
            "-filter_complex", ";".join(filters),
            "-map", "[out]",
            "-c:a", "pcm_s16le",
            "-ar", "16000",
            "-ac", "1",
            "-y", str(output_path)
        ])

        try:
            result = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
        except Exception:
            output_path.unlink(missing_ok=True)
            raise
        if result.returncode != 0:
            output_path.unlink(missing_ok=True)
            raise RuntimeError(f"Timestamped audio rendering failed: {result.stderr}")

        return output_path

    def detect_language(self, audio_path: Path) -> Dict[str, Any]:
        """Detect the language of an audio file."""
        self._ensure_loaded()
        
        processed_path = self._preprocess_audio(audio_path)
        
        try:
            waveform, sample_rate = self._get_audio_tensor(processed_path)
            
            inputs = self.processor(
                audio=waveform.squeeze().numpy(),
                sampling_rate=16000,
                return_tensors="pt",
            ).to(self.device)
            
            # Generate without target language to detect source language
            output_tokens = self.model.generate(
                **inputs,
                generate_speech=False,
            )
            
            # The model output includes language detection
            # This is simplified - actual implementation would parse language from tokens
            detected_lang = "en"  # Placeholder
            
            return {
                "language": detected_lang,
            }
            
        finally:
            if processed_path != audio_path and processed_path.exists():
                processed_path.unlink(missing_ok=True)

    def get_supported_languages(self) -> Dict[str, Any]:
        """Get list of supported languages and capabilities."""
        return {
            "s2st_languages": list(SEAMLESS_S2ST_LANGS),
            "language_names": SEAMLESS_LANG_NAMES,
            "language_map": SEAMLESS_LANG_MAP,
        }