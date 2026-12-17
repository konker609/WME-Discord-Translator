"""Offline English/Spanish detection. No translation or network calls."""
import re
from functools import lru_cache
from engine import SPECIAL

class DetectionError(ValueError):
    pass

@lru_cache(maxsize=1)
def _detector():
    try:
        from lingua import Language, LanguageDetectorBuilder
    except ImportError as exc:
        raise DetectionError('Falta el detector de idioma. Ejecuta Actualizar_detector.bat o elige el idioma manualmente.') from exc
    detector = LanguageDetectorBuilder.from_languages(Language.ENGLISH, Language.SPANISH).build()
    return detector, {Language.ENGLISH:'en', Language.SPANISH:'es'}


def _scores(text):
    detector, codes = _detector()
    return [(codes[item.language], item.value) for item in detector.compute_language_confidence_values(text)]


def detect_direction(text, score_fn=None):
    # Ignore tokens which frequently distort detection in Discord/WME.
    clean = re.sub(SPECIAL, ' ', text, flags=re.IGNORECASE)
    clean = re.sub(r'\b(?:WME|Waze|SDK\+?|Greasy\s+Fork|Discord|URL|JSON|HTML|CSS|JavaScript|konker609)\b', ' ', clean, flags=re.IGNORECASE)
    words = re.findall(r'[^\W\d_]+', clean, flags=re.UNICODE)
    clean = ' '.join(words)
    if len(''.join(words)) < 2 or clean.casefold() in {'ok','no','si','script','scripts','beta','test','error','menu','normal','total','control','admin','editor','map','mapa'}:
        raise DetectionError('Idioma ambiguo o texto insuficiente. Selecciona inglés o español manualmente.')
    scores = sorted((score_fn or _scores)(clean), key=lambda x:x[1], reverse=True)
    if len(scores) != 2 or {x[0] for x in scores} != {'en','es'}:
        raise DetectionError('No se pudo identificar el idioma. Selecciónalo manualmente.')
    lang, confidence = scores[0]
    threshold = .90 if len(words) == 1 else .78
    if not (threshold <= confidence <= 1.0):
        raise DetectionError('Idioma ambiguo. Selecciona inglés o español manualmente.')
    return ('en-es' if lang == 'en' else 'es-en'), confidence
