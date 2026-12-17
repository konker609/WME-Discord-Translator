import tempfile
import unittest
from pathlib import Path
from preferences import DEFAULT, THEME_LABELS, load_settings, save_settings, validate_glossary

class PreferencesTests(unittest.TestCase):
    def test_missing_and_invalid(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'config.json'
            self.assertEqual(load_settings(p),DEFAULT)
            p.write_text('{bad',encoding='utf-8'); self.assertEqual(load_settings(p),DEFAULT)
            p.write_text('{"auto_select":"false","tray_on_close":false}',encoding='utf-8')
            self.assertEqual(load_settings(p),dict(DEFAULT,tray_on_close=False))
    def test_close_default_and_saved_choice(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"config.json"
            self.assertFalse(load_settings(p)["tray_on_close"])
            save_settings(p,dict(DEFAULT,tray_on_close=True))
            self.assertTrue(load_settings(p)["tray_on_close"])
    def test_roundtrip(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'config.json'; expected=dict(DEFAULT,auto_select=False)
            save_settings(p,expected); self.assertEqual(load_settings(p),expected)
    def test_all_named_themes_roundtrip(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'config.json'
            for theme in THEME_LABELS:
                save_settings(p,dict(DEFAULT,theme=theme))
                self.assertEqual(load_settings(p)['theme'],theme)
            for bad in (None, 'unknown', [], {}):
                save_settings(p,dict(DEFAULT,theme=bad))
                self.assertEqual(load_settings(p)['theme'],DEFAULT['theme'])
    def test_glossary(self):
        data={'conservar':{'WME':'WME'},'en-es':{},'es-en':{}}
        self.assertEqual(validate_glossary(data),data)
        for bad in ({},dict(data,**{'en-es':{'x':''}}),dict(data,conservar=[])):
            with self.assertRaises(ValueError): validate_glossary(bad)
