import unittest
import tempfile
from pathlib import Path
from diagnostics import anomaly, measured_backend, TranslationAnomaly, read_log, setup_log, LOGGER
from logging.handlers import RotatingFileHandler

class DiagnosticsTests(unittest.TestCase):
    def test_loop(self):
        self.assertEqual(anomaly('La ventana de scripts no está traducida.', 'mainstream'*100), 'repetición anómala')
    def test_spaced(self):
        self.assertIsNotNone(anomaly('hola', 'hello '*15))
    def test_valid(self):
        self.assertIsNone(anomaly('La ventana de scripts no está traducida.', 'The scripts window has not been translated.'))
    def test_intentional(self):
        self.assertIsNone(anomaly('hola '*9, 'hello '*9))
    def test_empty(self):
        self.assertEqual(anomaly('hola',' '),'salida vacía')
    def test_backend(self):
        with self.assertRaises(TranslationAnomaly):
            measured_backend(lambda *_:'mainstream'*100,1)('hola','es','en')
    def test_private_log(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'debug.log'
            self.assertTrue(setup_log(p))
            try:
                self.assertEqual(measured_backend(lambda *_:'Private output',3)('Private input','es','en'),'Private output')
                content=read_log(p)
                self.assertIn('T3',content)
                self.assertNotIn('Private input',content)
                self.assertNotIn('Private output',content)
            finally:
                for h in list(LOGGER.handlers):
                    if isinstance(h,RotatingFileHandler): LOGGER.removeHandler(h); h.close()

if __name__=='__main__': unittest.main()
