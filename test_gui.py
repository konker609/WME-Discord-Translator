"""GUI smoke tests with a simulated motor. Skips if Tk has no display."""
import json
from pathlib import Path
import tempfile
import time
import tkinter as tk
import unittest
from unittest.mock import patch, Mock

from app import App
from glossary_editor import GlossaryEditor
from preferences import DEFAULT, load_settings, save_settings
from appearance import PALETTES
import updater


class DemoMotor:
    def for_job(self, job):
        return lambda text, src, dst: 'Hello, map editor!'
    def close(self):
        pass


class GuiTests(unittest.TestCase):
    def setUp(self):
        try:
            self.root = tk.Tk()
        except tk.TclError as exc:
            self.skipTest(f'Tk needs a graphical display: {exc}')
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.path = Path(d.name)
        self.prefs = self.path / 'config.json'
        self.glossary = self.path / 'glosario.json'
        self.glossary.write_text(json.dumps({'conservar': {}, 'en-es': {}, 'es-en': {}}),encoding='utf-8')
        save_settings(self.prefs,dict(DEFAULT,global_hotkeys=False,glossary=False))
        with patch.object(App,'init_tray'), patch('app.setup_log',return_value=False):
            self.ui=App(self.root,settings_path=self.prefs,glossary_path=self.glossary,motor=DemoMotor(),enable_updates=False)
        self.addCleanup(self.ui.close)
        self.pump()

    def pump(self, predicate=lambda: True, timeout=4):
        deadline=time.monotonic()+timeout
        while time.monotonic()<deadline:
            self.root.update()
            self.root.update_idletasks()
            if predicate():
                return
            time.sleep(.025)
        self.fail('Interface response timed out')

    def test_translation_and_clipboard(self):
        self.ui.set_text(self.ui.source,'Hola, editor del mapa!')
        with patch('app.detect_direction',return_value=('es-en',.99)):
            self.ui.translate_button.invoke()
            self.pump(lambda:not self.ui.busy)
        self.assertEqual(self.ui.source_lang.get(),'Español')
        self.assertEqual(self.ui.output_lang.get(),'Inglés')
        self.assertEqual(self.ui.output.get('1.0','end-1c'),'Hello, map editor!')
        self.assertTrue(self.ui.copy_button.instate(['!disabled']))
        self.ui.copy_button.invoke()
        self.assertEqual(self.root.clipboard_get(),'Hello, map editor!')
        self.ui.source.insert('end',' más')
        self.pump(lambda:self.ui.copy_button.instate(['disabled']))
        self.assertEqual(self.ui.activity.get(),'Desactualizada')
        self.ui.clear()
        self.assertEqual(self.ui.output.get('1.0','end-1c'),'')
        self.assertFalse(self.root.bind('<Alt-KeyPress-z>'))

    def test_theme_and_compact_controls(self):
        for theme in ('light','graphite','midnight','black','dark','light'):
            self.ui.theme.set(theme)
            self.ui.set_theme()
            self.pump()
            self.assertEqual(self.ui.source.cget('background'),PALETTES[theme]['field'])
            self.assertEqual(load_settings(self.prefs)['theme'],theme)
        self.root.geometry('550x700')
        self.pump(lambda:self.ui.compact)
        self.pump()
        for w in (self.ui.translate_button,self.ui.copy_button,self.ui.status_label):
            self.assertGreater(w.winfo_height(),15)
            self.assertLessEqual(w.winfo_rooty()+w.winfo_height(),self.root.winfo_rooty()+self.root.winfo_height())
        before=self.ui.use_glossary.get()
        self.ui.glossary_toggle.invoke()
        self.assertNotEqual(before,self.ui.use_glossary.get())

    def test_auto_theme_and_selector(self):
        from preferences import THEME_LABELS
        from tkinter import ttk
        self.ui.open_settings(); self.pump()
        def controls(widget):
            yield widget
            for child in widget.winfo_children():
                yield from controls(child)
        selector=next(w for w in controls(self.ui.settings_window) if isinstance(w,ttk.Combobox))
        self.assertEqual(tuple(selector['values']),tuple(THEME_LABELS.values()))
        with patch('appearance.system_theme',return_value='light'):
            selector.set('Automático')
            selector.event_generate('<<ComboboxSelected>>')
            self.pump(lambda:self.ui.effective_theme=='light')
        self.assertEqual(load_settings(self.prefs)['theme'],'auto')
        with patch('appearance.system_theme',return_value='dark'):
            self.ui.next_theme_check=0.0
            self.pump(lambda:self.ui.effective_theme=='dark')
        self.assertEqual(self.ui.source.cget('background'),PALETTES['dark']['field'])
        self.assertEqual(load_settings(self.prefs)['theme'],'auto')
    def test_glossary_edit(self):
        saved=Mock()
        ge=GlossaryEditor(self.root,self.glossary,self.ui.palette,saved)
        ge.key.set('123'); ge.value.set('uno dos tres')
        self.assertTrue(ge.apply())
        self.assertEqual(len(ge.rows),1)
        ge.tree.selection_set(next(iter(ge.rows)))
        ge.select()
        self.pump()
        self.assertEqual(ge.selected,'123')
        ge.value.set('nuevo')
        with patch('glossary_editor.messagebox.askyesno',return_value=False):
            ge.new()
        self.assertEqual(ge.value.get(),'nuevo')
        self.assertTrue(ge.apply())
        ge.key.set('WME'); ge.value.set('WME')
        self.assertTrue(ge.apply())
        iid=next(k for k,v in ge.rows.items() if v[0]=='WME')
        ge.tree.selection_set(iid)
        ge.select()
        ge.delete()
        ge.save()
        self.assertEqual(json.loads(self.glossary.read_text(encoding='utf-8'))['conservar'],{'123':'nuevo'})
        saved.assert_called_once()

    def test_update_notice_and_download(self):
        self.ui.enable_updates=True
        release=updater.Release('0.3.2','a'*64,123,'Actualización de prueba')
        stage=self.path/'stage-demo'; stage.mkdir()
        with patch('updater.check_update',return_value=release):
            self.ui.check_for_updates(False)
            self.pump(lambda:self.ui.update_release is not None)
        self.assertTrue(self.ui.update_banner.winfo_ismapped())
        self.ui.open_update(); self.pump()
        with patch('updater.prepare_update',return_value=stage):
            self.ui.update_next()
            self.pump(lambda:self.ui.update_stage is not None)
        self.assertEqual(self.ui.update_dialog_button.cget('text'),'Reiniciar e instalar')
        self.assertIn('verificada',self.ui.update_status.get())

    def test_old_preferences_migrate(self):
        self.prefs.write_text('{"glossary":false,"auto_select":false}',encoding='utf-8')
        data=load_settings(self.prefs)
        self.assertEqual(data['theme'],'dark')
        self.assertTrue(data['global_hotkeys'])
        self.assertFalse(data['auto_select'])
        self.assertFalse(data['glossary'])


if __name__=='__main__':
    unittest.main()
