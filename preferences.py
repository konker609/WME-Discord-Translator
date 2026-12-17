import json
from pathlib import Path

THEME_LABELS = {
    'light': 'Claro',
    'dark': 'Oscuro',
    'graphite': 'Grafito',
    'midnight': 'Medianoche',
    'black': 'Negro total',
    'auto': 'Automático',
}

DEFAULT = {'auto_select': True, 'tray_on_close': False, 'glossary': True,
           'theme': 'dark', 'global_hotkeys': True, 'check_updates': True}


def normalize_settings(data):
    if not isinstance(data, dict):
        return DEFAULT.copy()
    output = DEFAULT.copy()
    for key, default in DEFAULT.items():
        value = data.get(key)
        if isinstance(default, bool):
            if type(value) is bool:
                output[key] = value
        elif key == 'theme' and isinstance(value, str) and value in THEME_LABELS:
            output[key] = value
    return output


def load_settings(path):
    try:
        return normalize_settings(json.loads(Path(path).read_text(encoding='utf-8-sig')))
    except (OSError, ValueError, TypeError):
        return DEFAULT.copy()


def save_settings(path, settings):
    path = Path(path)
    tmp = path.with_suffix('.tmp')
    tmp.write_text(json.dumps(normalize_settings(settings), ensure_ascii=False, indent=2), encoding='utf-8')
    tmp.replace(path)


def validate_glossary(data):
    if not isinstance(data, dict) or set(data) != {'conservar', 'en-es', 'es-en'}:
        raise ValueError('Se requieren conservar, en-es y es-en.')
    for group in data.values():
        if not isinstance(group, dict) or not all(isinstance(k, str) and k.strip() and isinstance(v, str) and v.strip() for k, v in group.items()):
            raise ValueError('Cada término y traducción debe ser texto no vacío.')
    return data
