import unittest
from language_detection import detect_direction, DetectionError

class DetectionTests(unittest.TestCase):
    def test_english(self):
        self.assertEqual(detect_direction('The scripts window is not translated.', lambda _: [('en',.99),('es',.01)]),('en-es',.99))
    def test_spanish(self):
        self.assertEqual(detect_direction('La ventana de scripts no está traducida.', lambda _: [('es',.99),('en',.01)]),('es-en',.99))
    def test_ambiguous(self):
        with self.assertRaises(DetectionError): detect_direction('The script', lambda _: [('en',.55),('es',.45)])
    def test_neutral(self):
        for text in ('OK','WME','https://waze.com','`foo`','123','scripts'):
            with self.subTest(text=text), self.assertRaises(DetectionError): detect_direction(text,lambda _: self.fail('Should not classify neutral text'))
    def test_protected(self):
        def scores(text):
            self.assertEqual(text,'La ventana no está traducida')
            return [('es',.95),('en',.05)]
        self.assertEqual(detect_direction('WME La ventana no está traducida `code` https://example.com <@123>',scores)[0],'es-en')
    def test_missing_scores(self):
        with self.assertRaises(DetectionError): detect_direction('hello there',lambda _: [])
    def test_single_word(self):
        with self.assertRaises(DetectionError): detect_direction('hello',lambda _: [('en',.85),('es',.15)])
