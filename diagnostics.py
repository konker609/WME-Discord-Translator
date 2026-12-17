"""Local bounded diagnostics; never record source or translated text."""
import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path
from version import VERSION
from importlib.metadata import version, PackageNotFoundError
import platform
import re
import time

LOG_PATH = Path(__file__).with_name('depuracion.log')
LOG_LIMIT = 256 * 1024
LOGGER = logging.getLogger('wme_translator.diagnostics')
LOGGER.setLevel(logging.INFO)
LOGGER.propagate = False
LOGGER.addHandler(logging.NullHandler())

def setup_log(path=LOG_PATH):
    if any(isinstance(h, RotatingFileHandler) for h in LOGGER.handlers):
        return True
    try:
        handler = RotatingFileHandler(path, maxBytes=LOG_LIMIT, backupCount=1, encoding='utf-8')
        handler.setFormatter(logging.Formatter('%(asctime)s | %(levelname)s | %(message)s', datefmt='%Y-%m-%d %H:%M:%S'))
        LOGGER.addHandler(handler)
    except OSError:
        return False
    versions = []
    for name in ('argostranslate', 'ctranslate2', 'minisbd', 'lingua-language-detector'):
        try: v = version(name)
        except PackageNotFoundError: v = 'no instalado'
        versions.append(f'{name}={v}')
    LOGGER.info('Inicio v%s | Python=%s | SO=%s | %s', VERSION, platform.python_version(), platform.system(), ' | '.join(versions))
    return True

def read_log(path=LOG_PATH):
    parts = []
    for file in (Path(str(path)+'.1'), path):
        try: parts.append(file.read_text(encoding='utf-8', errors='replace'))
        except FileNotFoundError: pass
    return ''.join(parts) or 'Todavía no hay eventos registrados.'

# Catch long loops such as mainstreammainstream... or repeated words.
# Require at least eight repetitions and do not flag intentionally repetitive input.
REPETITION = re.compile(r'([^\W\d_]{3,40})\1{7,}|\b([^\W\d_]{2,40})(?:\s+\2){7,}\b', re.IGNORECASE)

def anomaly(source, output):
    if not output.strip():
        return 'salida vacía'
    if REPETITION.search(output) and not REPETITION.search(source):
        return 'repetición anómala'
    if len(output) > max(512, 6 * len(source)):
        return 'expansión excesiva'
    return None

class TranslationAnomaly(ValueError):
    pass

def measured_backend(backend, job):
    def run(text, src, dst):
        start = time.monotonic()
        LOGGER.info('T%d | motor %s→%s | entrada=%d caracteres', job, src, dst, len(text))
        try:
            output = backend(text, src, dst)
        except Exception as exc:
            LOGGER.error('T%d | motor falló | tipo=%s | %.3fs', job, type(exc).__name__, time.monotonic()-start)
            raise
        issue = anomaly(text, output)
        LOGGER.info('T%d | motor salida=%d caracteres | %.3fs | anomalía=%s', job, len(output), time.monotonic()-start, issue or 'no')
        if issue:
            raise TranslationAnomaly(issue)
        return output
    return run
