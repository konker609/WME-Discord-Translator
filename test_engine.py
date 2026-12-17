import unittest
from engine import translate_text, load_glossary as _load_glossary
from pathlib import Path

def load_glossary(direction):
    return _load_glossary(direction, Path(__file__).with_name("glosario.predeterminado.json"))

class EngineTests(unittest.TestCase):
    def test_exact(self):
        self.assertEqual(translate_text('Bypassed Warnings','en-es',lambda *_: self.fail(),load_glossary('en-es')),('Avisos omitidos',False))
    def test_markers(self):
        result, fallback=translate_text('WME https://example.com/abc `foo` <@123> UR','en-es',lambda t,*_:t.lower(),load_glossary('en-es'))
        self.assertEqual(result,'WME https://example.com/abc `foo` <@123> UR'); self.assertFalse(fallback)
    def test_fallback(self):
        result,fallback=translate_text('Hello WME!','en-es',lambda t,*_: 'Hola' if t=='Hello' else 'broken',load_glossary('en-es'))
        self.assertEqual(result,'Hola WME!'); self.assertTrue(fallback)
    def test_direction(self):
        self.assertEqual(translate_text('hola','es-en',lambda t,s,d:f'{s}:{d}:{t}',{}),('es:en:hola',False))
    def test_empty(self):
        with self.assertRaises(ValueError): translate_text(' ','en-es',lambda *_:'',{})
    def test_boundary(self):
        self.assertEqual(translate_text('YOUR','en-es',lambda t,*_:t,load_glossary('en-es')),('YOUR',False))
    def test_no_glossary_still_preserves_url(self):
        self.assertEqual(translate_text('https://example.org','en-es',lambda *_:self.fail(),{}),('https://example.org',False))

if __name__=='__main__': unittest.main()
