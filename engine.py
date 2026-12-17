"""Translation helpers, independent of the GUI."""
import json
import re
from pathlib import Path

GLOSSARY = Path(__file__).with_name('glosario.json')
GLYPH = r'[\U0001F000-\U0001FAFF\u2600-\u27bf\u2300-\u23ff\u2b50\u2b55\u2764](?:\ufe0f)?[\U0001F3FB-\U0001F3FF]?'
EMOJI = r'(?:[0-9#*]\ufe0f?\u20e3|' + GLYPH + r'(?:\u200d' + GLYPH + r')*)'
SPECIAL = (r'```[\s\S]*?```|`[^`\n]+`|\]\(https?://[^\s]+\)|https?://[^\s<>]+'
           r'|<[@#][!&]?\d+>|<a?:\w+:\d+>|<t:\d+(?::[tTdDfFR])?>|@(?:everyone|here)\b'
           r'|:[A-Za-z0-9_+-]+:|\*{1,3}|~~|\|\||__|\[|\]|(?<!\w)_(?=\w)|(?<=\w)_(?!\w)'
           r'|(?m:^[ \t]*(?:>+|#{1,3}|[-+] |\d+\. )\s*)|' + EMOJI)
def load_glossary(direction, path=GLOSSARY):
    from preferences import validate_glossary
    data = validate_glossary(json.loads(path.read_text(encoding='utf-8-sig')))
    terms = data['conservar'] | data[direction]
    if not all(isinstance(k, str) and k and isinstance(v, str) and v for k,v in terms.items()):
        raise ValueError('Glosario incorrecto: utiliza textos no vacíos.')
    return terms


def translate_text(text, direction, backend, terms):
    """Use full sentences first; fallback if model changes a protected marker."""
    if direction not in ('en-es','es-en'):
        raise ValueError('Dirección no válida.')
    src, dst = direction.split('-')
    if not text.strip():
        raise ValueError('No hay texto para traducir.')
    if len(text) > 16000:
        raise ValueError('Máximo de 16.000 caracteres por traducción.')
    # Keep code blocks and line structure outside the model.
    parts = re.split(r'(```[\s\S]*?```|\r\n|\n|\r)', text)
    rendered = []
    used = False
    for i, part in enumerate(parts):
        if i % 2 or not part.strip():
            rendered.append(part)
            continue
        core = part.strip()
        result, fallback = _line(core,src,dst,backend,terms)
        rendered.append(part[:len(part)-len(part.lstrip())]+result.strip()+part[len(part.rstrip()):])
        used |= fallback
    return ''.join(rendered), used


def _line(text,src,dst,backend,terms):
    # Exact words, case insensitive for glossary; never modify protected URLs/code.
    lookup = {k.casefold():v for k,v in terms.items()}
    alternatives = '|'.join(re.escape(k) for k in sorted(terms, key=len, reverse=True))
    pattern = SPECIAL + (r'|(?<!\w)(?P<term>' + alternatives + r')(?!\w)' if alternatives else '')
    rx = re.compile(pattern, re.IGNORECASE)
    matches = list(rx.finditer(text))
    def protected(m):
        return lookup.get(m.group().casefold(),m.group()) if m.lastgroup=='term' else m.group()
    if not matches:
        if not any(c.isalpha() for c in text): return text,False
        return backend(text,src,dst), False
    if len(matches)==1 and matches[0].span()==(0,len(text)):
        return protected(matches[0]), False
    values=[]; chunks=[]; pos=0
    prefix='ZXQWME'
    while prefix.lower() in text.lower():
        prefix+='X'
    for i,m in enumerate(matches):
        token=f'{prefix}{i}QXZ'
        values.append((token,protected(m)))
        chunks.extend((text[pos:m.start()],token)); pos=m.end()
    chunks.append(text[pos:]); masked=''.join(chunks)
    if not any(c.isalpha() for c in ''.join(chunks[::2])):
        return ''.join(v if i%2==0 else values[i//2][1] for i,v in enumerate(chunks)),False
    if len(values) <= 64:
        result=backend(masked,src,dst)
        marker=re.compile(prefix+r'[0-9]+QXZ',re.I)
        if ([m.group().upper() for m in marker.finditer(result)] == [t for t,_ in values]
                and prefix not in marker.sub('', result).upper()):
            replacements=dict(values)
            return marker.sub(lambda m:replacements[m.group().upper()],result),False
    # No broken markers or missing technical terms in fallback output.
    result=[]; pos=0
    def fragment(s):
        if not any(c.isalpha() for c in s): return s
        stripped=s.strip()
        return s[:len(s)-len(s.lstrip())]+backend(stripped,src,dst).strip()+s[len(s.rstrip()):]
    for m,(_,value) in zip(matches,values):
        result.extend((fragment(text[pos:m.start()]),value)); pos=m.end()
    result.append(fragment(text[pos:]))
    return ''.join(result),True


def argos_backend(text, src, dst):
    from argostranslate import translate
    return translate.translate(text,src,dst)
