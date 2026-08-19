from abc import ABC, abstractmethod
from typing import List, Dict, Any
from utils.logger import print_info, print_warning

class BaseTranslator(ABC):
    """Abstract base class for translation backends."""

    @abstractmethod
    def translate_text(self, text: str, source_lang: str, target_lang: str) -> str:
        """Translates a single text string."""
        pass

    def translate_segments(self, segments: List[Dict[str, Any]], source_lang: str, target_lang: str = "en") -> List[Dict[str, Any]]:
        """
        Translates a list of transcription segments while preserving segment timestamps.
        segments format: [{'start': float, 'end': float, 'text': str}]
        """
        if source_lang.lower() == target_lang.lower():
            print_info(f"Source language '{source_lang}' matches target language '{target_lang}'. Skipping translation.")
            return segments

        translated_segments = []
        for i, seg in enumerate(segments):
            orig_text = seg["text"]
            try:
                translated_text = self.translate_text(orig_text, source_lang=source_lang, target_lang=target_lang)
            except Exception as e:
                print_warning(f"Translation failed for segment {i}: {e}. Keeping original text.")
                translated_text = orig_text

            translated_segments.append({
                "start": seg["start"],
                "end": seg["end"],
                "text": translated_text,
                "original_text": orig_text
            })

        return translated_segments


class DeepTranslatorBackend(BaseTranslator):
    """Translation implementation using deep-translator (Google Translate engine)."""

    def translate_text(self, text: str, source_lang: str, target_lang: str) -> str:
        if not text or not text.strip():
            return text

        try:
            from deep_translator import GoogleTranslator
        except ImportError as e:
            raise RuntimeError("`deep-translator` is not installed. Please run `pip install deep-translator`.") from e

        try:
            translator = GoogleTranslator(source=source_lang, target=target_lang)
            translated = translator.translate(text)
            return translated if translated else text
        except Exception as e:
            # Fallback to auto source detection or return original text if translation fails
            try:
                translator = GoogleTranslator(source="auto", target=target_lang)
                translated = translator.translate(text)
                return translated if translated else text
            except Exception:
                print_warning(f"Could not translate text segment ('{text[:30]}...'). Using original text.")
                return text
