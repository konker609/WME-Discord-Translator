import os
import time
import unittest
from unittest.mock import Mock
from engine import translate_text
from diagnostics import TranslationAnomaly, anomaly
from language_detection import detect_direction
from motor_local import LocalMotor
from app import App

def fake(text,src,dst):
    if text=='hang': time.sleep(10)
    if text=='loop': return 'mainstream'*205
    if text=='error': raise ValueError('secret input')
    if text=='pid': return str(os.getpid())
    return text.upper()

class WorkerTests(unittest.TestCase):
    def setUp(self):
        self.motor=LocalMotor(fake,5)
        self.addCleanup(self.motor.close)

    def call(self,text):
        return self.motor.for_job(1)(text,'es','en')

    def test_isolation(self):
        pid=self.call('pid')
        self.assertNotEqual(pid,str(os.getpid()))
        self.assertEqual(self.call('pid'),pid)
        self.motor.close()
        self.assertEqual(self.call('hola'),'HOLA')

    def test_loop(self):
        with self.assertLogs('wme_translator.diagnostics', level='WARNING') as logs:
            with self.assertRaises(TranslationAnomaly): self.call('loop')
        self.assertEqual(sum('único reintento' in line for line in logs.output),1)
        self.assertIsNone(self.motor.process)
        self.assertEqual(self.call('mañana'),'MAÑANA')

    def test_timeout(self):
        self.call('start')
        self.motor.timeout=.1
        with self.assertRaises(TimeoutError): self.call('hang')
        self.assertIsNone(self.motor.process)
        self.motor.timeout=5
        self.assertEqual(self.call('hola'),'HOLA')

    def test_worker_exception(self):
        with self.assertRaises(RuntimeError) as err: self.call('error')
        self.assertNotIn('secret',str(err.exception))
        self.assertIsNone(self.motor.process)

class ContentTests(unittest.TestCase):
    def trans(self,s):
        return translate_text(s,'es-en',fake,{'zona escolar':'school zone'})[0]

    def test_layout(self):
        self.assertEqual(self.trans('  hola\r\n\r\n  qué tal  '),'  HOLA\r\n\r\n  QUÉ TAL  ')

    def test_multiline_code(self):
        code='```py\nprint("hola")\n```'
        self.assertEqual(self.trans('hola\n'+code+'\nadiós'),'HOLA\n'+code+'\nADIÓS')

    def test_emoji(self):
        seen=[]
        def check(t,*args):
            seen.append(t)
            return t.upper()
        s='hola 👩🏽‍💻 🇪🇸 ❤️ 😊 1️⃣'
        self.assertEqual(translate_text(s,'es-en',check,{})[0],s.replace('hola','HOLA'))
        self.assertTrue(all(x.isascii() for x in seen))

    def test_discord(self):
        s='**hola** ||zona escolar|| <@123> @here <t:1234:R> <:hola:123> [aquí](https://a.org/abc)'
        self.assertEqual(self.trans(s),s.replace('**hola**','**HOLA**').replace('zona escolar','school zone').replace('aquí','AQUÍ'))

    def test_only_tokens(self):
        self.assertEqual(translate_text('😊 <#33> `x`','es-en',lambda *_:self.fail(),{})[0],'😊 <#33> `x`')

    def test_expansion(self):
        self.assertEqual(anomaly('hola','0123456789'*100),'expansión excesiva')

    def test_clean_detection(self):
        def score(t):
            self.assertEqual(t,'hola amigo')
            return [('es',.98),('en',.02)]
        self.assertEqual(detect_direction('hola @everyone <t:333:F> amigo 😊',score)[0],'es-en')

    def test_stale(self):
        ui=Mock()
        ui.valid_for=('hola','auto',True,0)
        ui.snapshot.return_value=('hola','en-es',True,0)
        App.invalidate(ui)
        self.assertIsNone(ui.valid_for)
        ui.replace_button.config.assert_called_with(state='disabled')
        ui.copy_button.config.assert_called_with(state='disabled')

class ShortcutTests(unittest.TestCase):
    def test_translate_keys(self):
        ui=App.__new__(App)
        ui.start=Mock()
        ui.source,ui.output,ui.root=Mock(),Mock(),Mock()
        App.bind_translation_keys(ui)
        for widget in (ui.source,ui.output,ui.root):
            bindings=dict(c.args for c in widget.bind.call_args_list)
            self.assertNotIn('<Alt-KeyPress-z>',bindings)
            self.assertNotIn('<Alt-KeyPress-Z>',bindings)
            for key in ('<Control-Return>',):
                ui.start.reset_mock()
                self.assertEqual(bindings[key](object()),'break')
                ui.start.assert_called_once_with()
