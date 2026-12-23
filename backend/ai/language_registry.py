"""Central language registry for supported languages and model compatibility."""

from typing import Dict, List, Tuple


class LanguageRegistry:
    """Central language registry class providing multilingual support."""

    LANGUAGE_MAP: Dict[str, str] = {
        "en": "English",
        "hi": "Hindi",
        "pa": "Punjabi",
        "bn": "Bengali",
        "gu": "Gujarati",
        "mr": "Marathi",
        "ta": "Tamil",
        "te": "Telugu",
        "es": "Spanish",
        "fr": "French",
        "de": "German",
        "ar": "Arabic",
        "ja": "Japanese",
        "bn": "Bengali",
        "gu": "Gujarati",
        "mr": "Marathi",
        "ta": "Tamil",
        "te": "Telugu",
        "kn": "Kannada",
        "ml": "Malayalam",
        "or": "Odia",
        "as": "Assamese",
        "ur": "Urdu",
    }

    NAME_TO_CODE: Dict[str, str] = {v: k for k, v in LANGUAGE_MAP.items()}

    SUPPORTED_LANGUAGES: List[Dict[str, str]] = [
        {"code": "en", "name": "English"},
        {"code": "hi", "name": "Hindi"},
        {"code": "pa", "name": "Punjabi"},
        {"code": "bn", "name": "Bengali"},
        {"code": "gu", "name": "Gujarati"},
        {"code": "mr", "name": "Marathi"},
        {"code": "ta", "name": "Tamil"},
        {"code": "te", "name": "Telugu"},
        {"code": "es", "name": "Spanish"},
        {"code": "fr", "name": "French"},
        {"code": "de", "name": "German"},
        {"code": "ar", "name": "Arabic"},
        {"code": "ja", "name": "Japanese"},
        {"code": "kn", "name": "Kannada"},
        {"code": "ml", "name": "Malayalam"},
        {"code": "or", "name": "Odia"},
        {"code": "as", "name": "Assamese"},
        {"code": "ur", "name": "Urdu"},
    ]

    TRANSLATION_CAPABILITIES: Dict[str, List[str]] = {
        "en": ["hi", "pa", "bn", "gu", "mr", "ta", "te", "es", "fr", "de", "ar", "ja", "zh", "kn", "ml", "or", "as", "ur"],
        "hi": ["en", "pa", "bn", "gu", "mr", "ta", "te", "es", "fr", "de", "bn", "gu", "mr", "ta", "te"],
        "pa": ["en", "hi", "bn", "gu", "mr", "ta", "te", "es", "fr", "hi", "bn", "gu", "mr"],
        "bn": ["en", "hi", "pa", "gu", "mr", "es", "fr", "hi", "pa", "gu", "mr"],
        "gu": ["en", "hi", "pa", "bn", "es", "fr", "hi", "pa", "bn", "mr"],
        "mr": ["en", "hi", "pa", "bn", "es", "fr", "hi", "pa", "bn", "gu"],
        "ta": ["en", "hi", "pa", "bn", "es", "fr", "hi", "bn", "gu"],
        "te": ["en", "hi", "pa", "bn", "es", "fr", "hi", "bn", "gu"],
        "es": ["en", "hi", "pa", "bn", "es", "fr", "de", "hi", "pa", "bn"],
        "fr": ["en", "hi", "pa", "bn", "es", "fr", "de", "hi", "pa", "bn"],
        "de": ["en", "es", "fr", "en", "es", "fr"],
        "ar": ["en", "en"],
        "ja": ["en", "hi", "pa", "bn", "gu", "mr", "ta", "te", "es", "fr", "de", "ja"],
        "kn": ["en", "hi", "ta", "te", "kn", "ml"],
        "ml": ["en", "hi", "ta", "te", "kn", "ml"],
        "or": ["en", "hi", "bn", "gu", "or", "as"],
        "as": ["en", "hi", "bn", "gu", "or", "as"],
        "ur": ["en", "hi", "bn", "gu", "ur", "ar"],
        "zh": ["en", "hi", "pa", "bn", "gu", "mr", "ta", "te", "es", "fr", "de", "zh"],
    }

    TTS_CAPABILITIES: Dict[str, bool] = {
        "en": True,
        "hi": True,
        "pa": True,
        "bn": True,
        "gu": True,
        "mr": True,
        "ta": True,
        "te": True,
        "es": True,
        "fr": True,
        "de": True,
        "ar": False,
        "ja": True,  # Japanese TTS supported via fallback/fallback methods
        "kn": True,
        "ml": True,
        "or": True,
        "as": True,
        "ur": True,
        "zh": True,  # Chinese (Mandarin) TTS supported via fallback
    }

    @classmethod
    def get_language_code(cls, name: str) -> str:
        """Get language code from display name."""
        code = cls.NAME_TO_CODE.get(name)
        if code:
            return code
        if name in cls.LANGUAGE_MAP:
            return name
        return "en"

    @classmethod
    def get_language_name(cls, code: str) -> str:
        """Get display name from language code."""
        return cls.LANGUAGE_MAP.get(code, "English")

    @classmethod
    def get_supported_languages(cls) -> List[Dict[str, str]]:
        """Get list of all supported languages."""
        return cls.SUPPORTED_LANGUAGES

    @classmethod
    def check_translation_support(cls, from_code: str, to_code: str) -> bool:
        """Check if translation from one language to another is supported."""
        if from_code == to_code:
            return True
        supported = cls.TRANSLATION_CAPABILITIES.get(from_code, [])
        return to_code in supported

    @classmethod
    def check_tts_support(cls, code: str) -> bool:
        """Check if TTS is available for a language."""
        return cls.TTS_CAPABILITIES.get(code, False)

    @classmethod
    def get_supported_target_languages(cls, from_code: str) -> List[str]:
        """Get list of target languages supported for translation from a source language."""
        supported = cls.TRANSLATION_CAPABILITIES.get(from_code, [])
        result = list(supported)
        if from_code not in result:
            result.append(from_code)
        return result
    
    @classmethod
    def get_instance(cls):
        """Get singleton instance."""
        return cls()


# Module-level functions for convenience
SUPPORTED_LANGUAGES_list: List[Dict[str, str]] = LanguageRegistry.SUPPORTED_LANGUAGES


def get_language_code(name: str) -> str:
    """Get language code from display name."""
    return LanguageRegistry.get_language_code(name)


def get_language_name(code: str) -> str:
    """Get display name from language code."""
    return LanguageRegistry.get_language_name(code)


def check_translation_support(from_code: str, to_code: str) -> bool:
    """Check if translation from one language to another is supported."""
    return LanguageRegistry.check_translation_support(from_code, to_code)


def check_tts_support(code: str) -> bool:
    """Check if TTS is available for a language."""
    return LanguageRegistry.check_tts_support(code)


def get_supported_target_languages(from_code: str) -> List[str]:
    """Get list of target languages supported for translation from a source language."""
    return LanguageRegistry.get_supported_target_languages(from_code)