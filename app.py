import os
import shutil
import json
import time
from pathlib import Path
from preferences import THEME_LABELS, load_settings, save_settings, validate_glossary
from appearance import apply_palette, resolve_theme
from version import VERSION
import updater
import native_launcher
from brand_icon import make_icon
from PIL import ImageTk
from glossary_editor import GlossaryEditor
import win_tools as win
import sys
import ctypes
from ctypes import wintypes
import queue
import threading
import tkinter as tk
from tkinter import ttk, messagebox
from engine import load_glossary, translate_text, GLOSSARY
from motor_local import LocalMotor
from diagnostics import LOGGER, setup_log, read_log, anomaly, TranslationAnomaly
from language_detection import detect_direction, DetectionError

os.environ['ARGOS_DEVICE_TYPE']='cpu'
os.environ['ARGOS_CHUNK_TYPE']='MINISBD'
os.environ['ARGOS_MODEL_PROVIDER']='OPENNMT'

class Hotkeys:
    def __init__(self, events, generation):
        self.events=events
        self.generation=generation
        self.thread_id=None
        self.stop_event=threading.Event()
        self.thread=threading.Thread(target=self.run,daemon=True)
        self.thread.start()
    def run(self):
        user=ctypes.windll.user32; kernel=ctypes.windll.kernel32
        msg=wintypes.MSG()
        user.PeekMessageW(ctypes.byref(msg),None,0,0,0)
        self.thread_id=kernel.GetCurrentThreadId()
        registered=[]
        try:
            for i,key in ((1,0x31),(2,0x32),(3,0x33)):
                if user.RegisterHotKey(None,i,0x0001|0x0002|0x4000,key): registered.append(i)
            self.events.put(('hotkeys', (self.generation, registered)))
            while not self.stop_event.is_set():
                result=user.GetMessageW(ctypes.byref(msg),None,0,0)
                if result<=0: break
                if msg.message==0x0312 and msg.wParam in registered:
                    self.events.put(('shortcut',(self.generation,{1:'en-es',2:'es-en',3:'auto'}[msg.wParam])))
        finally:
            for i in registered: user.UnregisterHotKey(None,i)
    def close(self):
        self.stop_event.set()
        if self.thread_id: ctypes.windll.user32.PostThreadMessageW(self.thread_id,0x0012,0,0)
        self.thread.join(timeout=1)

class App:
    def __init__(self, root, *, settings_path=None, glossary_path=None, motor=None, enable_updates=True):
        self.root=root; self.events=queue.Queue(); self.busy=False; self.hotkeys=None
        self.hotkey_generation=0
        self.motor=motor if motor is not None else LocalMotor()
        self.valid_for=None
        self.glossary_revision=0
        self.log_ready=setup_log(); self.job=0; self.debug_window=None; self.debug_text=None; self.debug_last=None
        self.settings_window=None; self.glossary_window=None
        self.settings_path=Path(settings_path) if settings_path is not None else Path(__file__).with_name('config.json')
        self.glossary_path=Path(glossary_path) if glossary_path is not None else GLOSSARY
        settings=load_settings(self.settings_path)
        self.direction=tk.StringVar(value='auto'); self.use_glossary=tk.BooleanVar(value=settings['glossary'])
        self.auto_select=tk.BooleanVar(value=settings['auto_select']); self.tray_on_close=tk.BooleanVar(value=settings['tray_on_close'])
        self.global_hotkeys=tk.BooleanVar(value=settings['global_hotkeys'])
        self.theme=tk.StringVar(value=settings['theme'])
        self.theme_label=tk.StringVar(value=THEME_LABELS[self.theme.get()])
        self.next_theme_check=0.0
        self.check_updates=tk.BooleanVar(value=settings['check_updates'])
        self.enable_updates=enable_updates
        self.update_release=None; self.update_stage=None
        self.update_checking=False; self.update_downloading=False
        self.update_dialog=None; self.update_launching=False
        self.update_status=tk.StringVar(value='Versión instalada: '+VERSION)
        self.update_notice_text=tk.StringVar(value='')
        self.update_action_text=tk.StringVar(value='Ver actualización')
        self.launcher_status=tk.StringVar(value='El ejecutable se crea en Windows.' if sys.platform!='win32' else 'Preparando el acceso ejecutable…')
        self.launcher_building=False
        self.launcher_after=None
        self.app_folder=Path(__file__).resolve().parent
        self.capture=None; self.origin=None; self.tray=None; self.exiting=False; self.pending=False
        self.status=tk.StringVar(value='Pega o escribe un mensaje para traducir.')
        self.hotstatus=tk.StringVar(value='Atajos globales desactivados.')
        self.activity=tk.StringVar(value='En espera')
        self.source_lang=tk.StringVar(value='Detección automática')
        self.output_lang=tk.StringVar(value='Idioma opuesto')
        self.source_count=tk.StringVar(value='0 caracteres')
        self.output_count=tk.StringVar(value='0 caracteres')
        self.autostart=tk.BooleanVar(value=False)
        if sys.platform=='win32':
            try: self.autostart.set(win.startup())
            except OSError: pass
        self.effective_theme=resolve_theme(self.theme.get())
        self.palette=apply_palette(root,self.effective_theme)
        root.title(f'WME Discord Translator · {VERSION}')
        self.app_icon=ImageTk.PhotoImage(make_icon(64),master=root)
        root.iconphoto(True,self.app_icon)
        root.geometry('1000x650')
        root.minsize(500,650)

        self.outer=ttk.Frame(root,padding=(18,14))
        self.outer.pack(fill='both',expand=True)
        self.outer.columnconfigure(0,weight=1)
        self.outer.rowconfigure(2,weight=1)
        header=ttk.Frame(self.outer)
        header.grid(row=0,column=0,sticky='ew',pady=(0,12))
        title=ttk.Frame(header)
        title.pack(side='left',fill='x',expand=True)
        self.title_label=ttk.Label(title,text='WME Discord Translator',style='Title.TLabel')
        self.title_label.pack(anchor='w')
        ttk.Label(title,text='Traducción local · Español e inglés',style='Muted.TLabel').pack(anchor='w',pady=(2,0))
        ttk.Button(header,text='Ajustes',command=self.open_settings).pack(side='right',anchor='n',pady=3)

        self.options=ttk.Frame(self.outer)
        self.options.grid(row=1,column=0,sticky='ew',pady=(0,10))
        self.direction_controls=ttk.Frame(self.options)
        for i,(label,value) in enumerate((('Automático','auto'),('EN → ES','en-es'),('ES → EN','es-en'))):
            ttk.Radiobutton(self.direction_controls,text=label,value=value,variable=self.direction,
                            style='Direction.TRadiobutton',takefocus=True).grid(row=0,column=i,padx=(0,4))
        self.glossary_toggle=ttk.Checkbutton(self.options,text='  Glosario Waze',variable=self.use_glossary,command=self.save_prefs,style='Switch.TCheckbutton')

        self.panels=ttk.Frame(self.outer)
        self.panels.grid(row=2,column=0,sticky='nsew')
        self.source_panel,self.source,self.source_tools=self.make_panel(
            self.panels,'Texto original',self.source_lang,self.source_count)
        ttk.Button(self.source_tools,text='Pegar',command=self.paste,style='Surface.TButton').pack(side='left')
        ttk.Button(self.source_tools,text='Limpiar',command=self.clear,style='Surface.TButton').pack(side='left',padx=6)
        self.result_panel,self.output,self.result_tools=self.make_panel(
            self.panels,'Traducción',self.output_lang,self.output_count)
        self.copy_button=ttk.Button(self.result_tools,text='Copiar',command=self.copy,style='Surface.TButton',state='disabled')
        self.copy_button.pack(side='left')
        self.replace_button=ttk.Button(self.result_tools,text='Pegar en origen…',command=self.replace_original,style='Surface.TButton',state='disabled')
        self.replace_button.pack(side='left',padx=6)
        ttk.Label(self.result_tools,text='Editable',style='CardMuted.TLabel').pack(side='right')

        self.actionbar=ttk.Frame(self.outer)
        self.actionbar.grid(row=3,column=0,sticky='ew',pady=(12,6))
        self.action_start=ttk.Frame(self.actionbar)
        self.translate_button=ttk.Button(self.action_start,text='Traducir',command=self.start,style='Primary.TButton')
        self.translate_button.pack(side='left')
        ttk.Label(self.action_start,text='Ctrl + Intro',style='Muted.TLabel').pack(side='left',padx=10)
        self.action_end=ttk.Frame(self.actionbar)
        ttk.Button(self.action_end,text='Depuración',command=self.open_debug).pack(side='left')
        ttk.Button(self.action_end,text='A la bandeja' if sys.platform=='win32' else 'Minimizar',command=self.hide).pack(side='left',padx=(6,0))
        self.progress=ttk.Progressbar(self.outer,mode='indeterminate',length=100)
        self.progress.grid(row=4,column=0,sticky='ew',pady=(0,6))
        self.progress.grid_remove()

        self.footer_separator=ttk.Separator(self.outer)
        self.footer_separator.grid(row=5,column=0,sticky='ew',pady=(1,7))
        footer=ttk.Frame(self.outer)
        footer.grid(row=6,column=0,sticky='ew')
        footer.columnconfigure(0,weight=1)
        self.status_label=ttk.Label(footer,textvariable=self.status,justify='left',wraplength=620)
        self.status_label.grid(row=0,column=0,sticky='ew')
        self.meta=ttk.Frame(footer)
        self.meta.grid(row=0,column=1,sticky='ne',padx=(10,0))
        ttk.Label(self.meta,textvariable=self.activity,style='Accent.TLabel').pack(anchor='e')
        ttk.Label(self.meta,text=f'v{VERSION}',style='Muted.TLabel').pack(anchor='e')
        self.update_banner=ttk.Frame(self.outer,style='Card.TFrame',padding=8)
        self.update_banner.grid(row=7,column=0,sticky='ew',pady=(9,0))
        ttk.Label(self.update_banner,textvariable=self.update_notice_text,
                  style='Card.TLabel',wraplength=280).pack(side='left',fill='x',expand=True)
        ttk.Button(self.update_banner,textvariable=self.update_action_text,
                   style='Primary.TButton',command=self.open_update).pack(side='right')
        self.update_banner.grid_remove()

        self.source.edit_modified(False); self.output.edit_modified(False)
        self.source.bind('<<Modified>>',self.source_changed)
        self.output.bind('<<Modified>>',self.output_changed)
        self.direction.trace_add('write',self.direction_changed)
        self.use_glossary.trace_add('write',self.invalidate)
        self.bind_translation_keys()
        self.compact=None
        self.narrow_actions=None
        self.layout_for_width(1000)
        self.root.bind('<Configure>',self.on_resize,add='+')
        self.set_hotkeys()
        root.protocol('WM_DELETE_WINDOW',lambda:self.hide() if self.tray_on_close.get() else self.close())
        self.poll_after=root.after(100,self.poll)
        if sys.platform=='win32': self.init_tray()
        if '--tray' in sys.argv and self.tray: root.after(100,self.hide)
        else: self.source.focus_set()
        self.update_after=root.after(1800,lambda:self.check_for_updates(False)) if enable_updates and self.check_updates.get() else None
        if sys.platform=='win32' and motor is None:
            self.launcher_after=root.after(2500,self.prepare_native_launcher)

    def make_panel(self,parent,title,language,count):
        card=ttk.Frame(parent,style='Card.TFrame',padding=12)
        top=ttk.Frame(card,style='Surface.TFrame')
        top.pack(fill='x',pady=(0,3))
        ttk.Label(top,text=title,style='Card.TLabel').pack(side='left')
        ttk.Label(top,textvariable=count,style='CardMuted.TLabel').pack(side='right')
        ttk.Label(card,textvariable=language,style='CardMuted.TLabel').pack(anchor='w',pady=(0,8))
        widget=self.textbox(card,style='Surface.TFrame')
        tools=ttk.Frame(card,style='Surface.TFrame')
        tools.pack(fill='x',pady=(9,0))
        return card,widget,tools

    def on_resize(self,event):
        if event.widget is self.root:
            self.layout_for_width(event.width)

    def layout_for_width(self,width):
        compact=width<820
        self.status_label.configure(wraplength=max(180,width-225))
        self.title_label.configure(style='CompactTitle.TLabel' if width<640 else 'Title.TLabel')
        narrow_actions=compact and width<640
        if self.compact==compact and self.narrow_actions==narrow_actions: return
        self.compact=compact; self.narrow_actions=narrow_actions
        for widget in (self.direction_controls,self.glossary_toggle,self.source_panel,self.result_panel,self.action_start,self.action_end):
            widget.grid_forget()
        for col in (0,1): self.panels.columnconfigure(col,weight=0,uniform='')
        for row in (0,1): self.panels.rowconfigure(row,weight=0,uniform='')
        self.options.columnconfigure(0,weight=1); self.options.columnconfigure(1,weight=0)
        self.direction_controls.grid(row=0,column=0,sticky='w')
        if compact:
            self.glossary_toggle.grid(row=0,column=1,sticky='e')
            self.panels.columnconfigure(0,weight=1)
            self.panels.rowconfigure(0,weight=1,uniform='panel')
            self.panels.rowconfigure(1,weight=1,uniform='panel')
            self.source_panel.grid(row=0,column=0,sticky='nsew',pady=(0,5))
            self.result_panel.grid(row=1,column=0,sticky='nsew',pady=(5,0))
        else:
            self.glossary_toggle.grid(row=0,column=1,sticky='e')
            self.panels.columnconfigure(0,weight=1,uniform='panel')
            self.panels.columnconfigure(1,weight=1,uniform='panel')
            self.panels.rowconfigure(0,weight=1)
            self.source_panel.grid(row=0,column=0,sticky='nsew',padx=(0,6))
            self.result_panel.grid(row=0,column=1,sticky='nsew',padx=(6,0))
        self.actionbar.columnconfigure(0,weight=1)
        if compact and width<640:
            self.action_start.grid(row=0,column=0,sticky='w')
            self.action_end.grid(row=1,column=0,sticky='w',pady=(6,0))
        else:
            self.action_start.grid(row=0,column=0,sticky='w')
            self.action_end.grid(row=0,column=1,sticky='e')

    def direction_changed(self,*_):
        self.update_languages()
        self.invalidate()

    def update_languages(self,resolved=None):
        direction=resolved or self.direction.get()
        source,target={'auto':('Detección automática','Idioma opuesto'),
                       'es-en':('Español','Inglés'),'en-es':('Inglés','Español')}[direction]
        self.source_lang.set(source)
        self.output_lang.set(target)

    def update_counts(self):
        for widget,label in ((self.source,self.source_count),(self.output,self.output_count)):
            count=len(widget.get('1.0','end-1c'))
            label.set(f'{count:,}'.replace(',','.')+' caracteres')

    def output_changed(self,event):
        if self.output.edit_modified():
            self.output.edit_modified(False)
            self.update_counts()
            self.refresh_output_actions()

    def refresh_output_actions(self):
        valid=(not self.busy and not self.pending and self.valid_for is not None
               and self.valid_for==self.snapshot() and bool(self.output.get('1.0','end-1c').strip()))
        self.copy_button.configure(state='normal' if valid else 'disabled')
        can_replace=valid and self.origin and self.origin[2]=='es-en'
        self.replace_button.configure(state='normal' if can_replace else 'disabled')

    def clear(self):
        if self.busy or self.pending:
            self.status.set('Espera a que termine la operación en curso.')
            return
        self.origin=None; self.valid_for=None
        self.set_text(self.source,''); self.set_text(self.output,'')
        self.update_languages(); self.refresh_output_actions()
        self.activity.set('En espera')
        self.status.set('Pega o escribe un mensaje para traducir.')
        self.source.focus_set()

    def refresh_theme(self):
        effective=resolve_theme(self.theme.get())
        if effective!=self.effective_theme:
            self.palette=apply_palette(self.root,effective)
            self.effective_theme=effective

    def set_theme(self):
        self.theme_label.set(THEME_LABELS[self.theme.get()])
        self.refresh_theme()
        self.save_prefs()

    def choose_theme(self,_event=None):
        for key,label in THEME_LABELS.items():
            if label==self.theme_label.get():
                self.theme.set(key)
                self.set_theme()
                break

    def set_hotkeys(self):
        self.hotkey_generation+=1
        if self.hotkeys:
            self.hotkeys.close()
            self.hotkeys=None
        if sys.platform!='win32':
            self.hotstatus.set('Atajos globales disponibles solo en Windows.')
        elif self.global_hotkeys.get():
            self.hotstatus.set('Registrando atajos globales…')
            self.hotkeys=Hotkeys(self.events,self.hotkey_generation)
        else:
            self.hotstatus.set('Atajos globales desactivados.')

    def change_hotkeys(self):
        self.set_hotkeys()
        self.save_prefs()

    def open_settings(self):
        if self.settings_window is not None and self.settings_window.winfo_exists():
            self.settings_window.lift(); return
        dialog=tk.Toplevel(self.root)
        self.settings_window=dialog
        dialog.title('Ajustes · WME Discord Translator')
        dialog.geometry('540x735'); dialog.minsize(480,690); dialog.transient(self.root)
        body=ttk.Frame(dialog,padding=18); body.pack(fill='both',expand=True)
        ttk.Label(body,text='Ajustes',style='Title.TLabel').pack(anchor='w',pady=(0,12))
        ttk.Label(body,text='Apariencia',style='Section.TLabel').pack(anchor='w')
        theme=ttk.Frame(body); theme.pack(fill='x',pady=(4,10))
        selector=ttk.Combobox(theme,textvariable=self.theme_label,values=list(THEME_LABELS.values()),
                              state='readonly',width=22)
        selector.pack(side='left',fill='x',expand=True)
        selector.bind('<<ComboboxSelected>>',self.choose_theme)
        ttk.Separator(body).pack(fill='x',pady=7)
        ttk.Label(body,text='Traducción y portapapeles',style='Section.TLabel').pack(anchor='w',pady=(3,5))
        ttk.Checkbutton(body,text='Activar atajos globales',variable=self.global_hotkeys,command=self.change_hotkeys,
                        state='normal' if sys.platform=='win32' else 'disabled').pack(anchor='w')
        ttk.Label(body,textvariable=self.hotstatus,style='Muted.TLabel',wraplength=430).pack(anchor='w',padx=5,pady=(0,5))
        ttk.Checkbutton(body,text='Copiar selección al usar un atajo global',variable=self.auto_select,
                        command=self.save_prefs).pack(anchor='w')
        ttk.Button(body,text='Editar glosario Waze',command=self.edit_glossary).pack(anchor='w',pady=5)
        ttk.Separator(body).pack(fill='x',pady=7)
        ttk.Label(body,text='Ventana e inicio',style='Section.TLabel').pack(anchor='w')
        ttk.Checkbutton(body,text='Ocultar en la bandeja al cerrar',variable=self.tray_on_close,command=self.save_prefs,
                        state='normal' if sys.platform=='win32' else 'disabled').pack(anchor='w',pady=(4,0))
        if sys.platform=='win32':
            ttk.Checkbutton(body,text='Iniciar con Windows',variable=self.autostart,command=self.toggle_startup).pack(anchor='w')
            ttk.Label(body,textvariable=self.launcher_status,style='Muted.TLabel',wraplength=440).pack(anchor='w',pady=(4,0))
            access=ttk.Frame(body); access.pack(fill='x',pady=(4,0))
            ttk.Button(access,text='Crear ejecutable',command=self.prepare_native_launcher).pack(side='left')
            ttk.Button(access,text='Abrir carpeta',command=self.open_app_folder).pack(side='left',padx=6)
        ttk.Separator(body).pack(fill='x',pady=7)
        ttk.Label(body,text='Actualizaciones',style='Section.TLabel').pack(anchor='w')
        ttk.Checkbutton(body,text='  Comprobar al iniciar',variable=self.check_updates,
                        style='Switch.TCheckbutton',command=self.save_prefs).pack(anchor='w',pady=3)
        ttk.Label(body,textvariable=self.update_status,style='Muted.TLabel',wraplength=440).pack(anchor='w')
        ttk.Button(body,text='Buscar actualizaciones',command=lambda:self.check_for_updates(True)).pack(anchor='w',pady=(4,0))
        bar=ttk.Frame(body); bar.pack(side='bottom',fill='x',pady=(12,0))
        ttk.Button(bar,text='Salir del traductor',command=self.close).pack(side='left')
        ttk.Button(bar,text='Cerrar',command=dialog.destroy).pack(side='right')
        dialog.configure(background=self.palette['base'])

    def open_app_folder(self):
        if sys.platform=='win32':
            try: os.startfile(str(self.app_folder))
            except OSError as exc: self.launcher_status.set('No se pudo abrir la carpeta: '+str(exc))

    def prepare_native_launcher(self):
        if sys.platform!='win32' or self.launcher_building: return
        self.launcher_building=True
        self.launcher_status.set('Generando el ejecutable con el icono…')
        def build():
            try:
                existed=native_launcher.existing_launcher(self.app_folder)
                path=native_launcher.create_launcher(self.app_folder)
                self.events.put(('launcher_ready',(path.name,not existed)))
            except Exception as exc:
                self.events.put(('launcher_error',str(exc)))
        threading.Thread(target=build,daemon=True).start()

    def check_for_updates(self, manual=False):
        if not self.enable_updates or self.update_checking or self.update_downloading: return
        if self.update_stage:
            if manual: self.open_update()
            return
        self.update_checking=True
        self.update_status.set('Buscando actualizaciones…')
        def check():
            try:
                result=updater.check_update(VERSION)
                self.events.put(('update_checked',(result,manual)))
            except Exception as exc:
                self.events.put(('update_error',(str(exc),manual,'check')))
        threading.Thread(target=check,daemon=True).start()

    def open_update(self):
        if not self.update_release: return
        if self.update_dialog is not None and self.update_dialog.winfo_exists():
            self.update_dialog.lift()
            return
        dialog=tk.Toplevel(self.root); self.update_dialog=dialog
        dialog.title('Actualizar traductor')
        dialog.geometry('520x390'); dialog.minsize(450,340); dialog.transient(self.root)
        dialog.configure(background=self.palette['base'])
        body=ttk.Frame(dialog,padding=18); body.pack(fill='both',expand=True)
        ttk.Label(body,text='Nueva versión '+self.update_release.version,style='Title.TLabel').pack(anchor='w')
        ttk.Label(body,text='Instalada: '+VERSION,style='Muted.TLabel').pack(anchor='w',pady=(4,12))
        notes=self.textbox(body)
        notes.configure(state='normal',height=4)
        notes.insert('1.0',self.update_release.notes or 'Mejoras y correcciones.')
        notes.configure(state='disabled')
        ttk.Label(body,textvariable=self.update_status,wraplength=420,style='Muted.TLabel').pack(anchor='w',pady=(8,5))
        ttk.Label(body,text='Se conservan los ajustes, glosario y modelos. Guarda cualquier texto antes de reiniciar.',
                  wraplength=420).pack(anchor='w',pady=(0,8))
        bar=ttk.Frame(body); bar.pack(fill='x')
        ttk.Button(bar,text='Más tarde',command=dialog.destroy).pack(side='left')
        self.update_dialog_button=ttk.Button(bar,text='Reiniciar e instalar' if self.update_stage else 'Descargar actualización',
                                            style='Primary.TButton',command=self.update_next)
        self.update_dialog_button.pack(side='right')
        if self.update_downloading: self.update_dialog_button.configure(state='disabled')

    def refresh_update_dialog(self):
        if self.update_dialog is not None and self.update_dialog.winfo_exists():
            self.update_dialog_button.configure(text='Reiniciar e instalar' if self.update_stage else 'Descargar actualización',
                                                state='disabled' if self.update_downloading else 'normal')

    def update_next(self):
        if self.update_downloading or not self.update_release: return
        if self.update_stage:
            if self.busy or self.pending or self.launcher_building:
                self.update_status.set('Espera a que termine la operación en curso.')
                return
            if self.glossary_window is not None and self.glossary_window.winfo_exists():
                self.update_status.set('Cierra primero el editor de glosario y guarda los cambios.')
                return
            if not messagebox.askyesno('Reiniciar e instalar',
                    'El traductor se cerrará y se abrirá con la nueva versión. El texto de la ventana no se guardará. ¿Continuar?',
                    parent=self.update_dialog):
                return
            try:
                updater.launch_helper(Path(__file__).parent,self.update_stage,os.getpid(),sys.executable)
                self.update_launching=True
                self.close()
            except (OSError,updater.UpdateError) as exc:
                self.update_status.set('No se pudo iniciar la actualización: '+str(exc))
            return
        self.update_downloading=True
        self.update_status.set('Descargando y verificando paquete…')
        self.refresh_update_dialog()
        release=self.update_release
        def download():
            try:
                stage=updater.prepare_update(Path(__file__).parent,release)
                self.events.put(('update_ready',stage))
            except Exception as exc:
                self.events.put(('update_error',(str(exc),True,'download')))
        threading.Thread(target=download,daemon=True).start()

    def snapshot(self):
        return (self.source.get('1.0','end-1c'),self.direction.get(),self.use_glossary.get(),self.glossary_revision)

    def bind_translation_keys(self):
        for widget in (self.source, self.output, self.root):
            for key in ('<Control-Return>',):
                widget.bind(key, self.keyboard_translate)

    def keyboard_translate(self, event=None):
        self.start()
        return 'break'

    def source_changed(self,event):
        if self.source.edit_modified():
            self.source.edit_modified(False)
            self.update_counts()
            self.update_languages()
            self.invalidate()

    def invalidate(self,*_):
        if self.valid_for is not None and self.snapshot()!=self.valid_for:
            self.valid_for=None
            self.origin=None
            self.copy_button.config(state='disabled')
            self.replace_button.config(state='disabled')
            self.activity.set('Desactualizada')
            self.status.set('El resultado está desactualizado. Pulsa Traducir de nuevo.')

    def reset_motor(self):
        if self.busy or self.pending:
            self.status.set('Espera a que termine la operación en curso.')
            return
        self.motor.close()
        LOGGER.info('Reinicio manual del motor')
        self.activity.set('En espera')
        self.status.set('Motor descargado. Se iniciará al traducir.')

    def textbox(self,parent,style='TFrame'):
        frame=ttk.Frame(parent,style=style)
        frame.pack(fill='both',expand=True)
        p=self.palette
        text=tk.Text(frame,wrap='word',font=('Segoe UI',11),width=1,height=1,undo=True,
                     padx=12,pady=10,relief='flat',borderwidth=0,highlightthickness=1,
                     background=p['field'],foreground=p['text'],insertbackground=p['text'],
                     selectbackground=p['selection'],selectforeground=p['on_selection'],
                     highlightbackground=p['border'],highlightcolor=p['accent'])
        scroll=ttk.Scrollbar(frame,command=text.yview)
        text.configure(yscrollcommand=scroll.set)
        scroll.pack(side='right',fill='y')
        text.pack(side='left',fill='both',expand=True)
        return text

    def set_text(self,widget,value):
        widget.delete('1.0','end'); widget.insert('1.0',value)
        if widget in (self.source,self.output):
            widget.edit_reset(); widget.edit_modified(False); self.update_counts()

    def paste(self):
        if self.busy or self.pending: return False
        try: value=self.root.clipboard_get()
        except tk.TclError: self.status.set('El portapapeles no contiene texto.'); return False
        if not value.strip(): self.status.set('El portapapeles está vacío.'); return False
        self.origin=None; self.replace_button.config(state='disabled')
        changed=value!=self.source.get('1.0','end-1c')
        self.set_text(self.source,value)
        if changed: self.update_languages(); self.invalidate()
        return True
    def start(self):
        if self.busy or self.pending: return
        snapshot=self.snapshot()
        value,direction,glossary,_=snapshot
        self.valid_for=None
        if len(value)>16000:
            self.origin=None
            self.copy_button.config(state='disabled')
            self.replace_button.config(state='disabled')
            self.activity.set('Revisar'); self.status.set('Máximo de 16.000 caracteres por traducción.')
            return
        if not value.strip():
            self.origin=None; self.set_text(self.output,''); self.copy_button.config(state='disabled'); self.replace_button.config(state='disabled'); self.activity.set('En espera'); self.status.set('Introduce o pega texto.'); return
        if self.origin and (value!=self.origin[1] or direction!=self.origin[2]): self.origin=None
        self.busy=True; self.replace_button.config(state='disabled'); self.translate_button.config(state='disabled'); self.copy_button.config(state='disabled')
        self.set_text(self.output,''); self.activity.set('Traduciendo…'); self.update_languages(); self.progress.grid(); self.progress.start(12); self.status.set('Detectando idioma y traduciendo…' if direction=='auto' else 'Traduciendo localmente…')
        self.job+=1; job=self.job
        LOGGER.info('T%d | inicio %s | entrada=%d caracteres | glosario=%s',job,direction,len(value),glossary)
        def work():
            started=time.monotonic()
            try:
                resolved=direction
                if direction=='auto':
                    resolved,confidence=detect_direction(value)
                    LOGGER.info('T%d | idioma detectado=%s | confianza=%.3f',job,resolved,confidence)
                terms=load_glossary(resolved,self.glossary_path) if glossary else {}
                LOGGER.info('T%d | dirección=%s | términos=%d',job,resolved,len(terms))
                result,fallback=translate_text(value,resolved,self.motor.for_job(job),terms)
                issue=anomaly(value,result)
                if issue:
                    self.motor.close()
                    raise TranslationAnomaly(issue)
                LOGGER.info('T%d | correcto | salida=%d caracteres | fragmentos=%s | %.3fs',job,len(result),fallback,time.monotonic()-started)
                self.events.put(('done',(result,fallback,resolved,snapshot)))
            except DetectionError as e:
                LOGGER.warning('T%d | detección no concluyente o no disponible',job)
                self.events.put(('detection',str(e)))
            except TranslationAnomaly as e:
                LOGGER.warning('T%d | salida rechazada: %s',job,e)
                self.events.put(('anomaly',str(e)))
            except Exception as e:
                LOGGER.error('T%d | error de traducción | tipo=%s | %.3fs',job,type(e).__name__,time.monotonic()-started)
                self.events.put(('error',str(e)))
        threading.Thread(target=work,daemon=True).start()
    def open_debug(self):
        if self.debug_window is not None and self.debug_window.winfo_exists():
            self.debug_window.deiconify(); self.debug_window.lift(); return
        dialog=tk.Toplevel(self.root); self.debug_window=dialog
        dialog.title('Depuración · WME Discord Translator')
        dialog.geometry('760x440'); dialog.minsize(500,300)
        dialog.configure(background=self.palette['base'])
        body=ttk.Frame(dialog,padding=14); body.pack(fill='both',expand=True)
        ttk.Label(body,text='Depuración',style='Title.TLabel').pack(anchor='w')
        ttk.Label(body,text='Registro local sin textos originales ni traducciones.',
                  style='Muted.TLabel',wraplength=460).pack(anchor='w',pady=(4,10))
        self.debug_text=self.textbox(body)
        self.debug_text.config(state='disabled',font=('Consolas',10),wrap='word')
        self.debug_last=None
        bar=ttk.Frame(body); bar.pack(fill='x',pady=(10,0))
        def refresh():
            if self.debug_window is not dialog or not dialog.winfo_exists(): return
            try:
                value=read_log() if self.log_ready else 'No se pudo abrir el archivo de depuración. Comprueba los permisos de la carpeta.'
            except OSError:
                value='No se pudo leer el archivo de depuración.'
            if value!=self.debug_last:
                self.debug_text.config(state='normal'); self.set_text(self.debug_text,value)
                self.debug_text.config(state='disabled'); self.debug_text.see('end'); self.debug_last=value
        def tick():
            if self.debug_window is not dialog or not dialog.winfo_exists(): return
            refresh(); dialog.after(1000,tick)
        def copy_log():
            refresh(); self.root.clipboard_clear(); self.root.clipboard_append(self.debug_last or '')
            self.root.update_idletasks()
        def close_debug():
            self.debug_window=None; self.debug_text=None; dialog.destroy()
        ttk.Button(bar,text='Copiar registro',command=copy_log).pack(side='left')
        ttk.Button(bar,text='Reiniciar motor',command=self.reset_motor).pack(side='left',padx=6)
        ttk.Button(bar,text='Cerrar',command=close_debug).pack(side='right')
        dialog.protocol('WM_DELETE_WINDOW',close_debug); tick()

    def copy(self):
        if self.valid_for!=self.snapshot(): return
        value=self.output.get('1.0','end-1c')
        if not value.strip(): return
        self.root.clipboard_clear(); self.root.clipboard_append(value); self.root.update_idletasks()
        self.status.set('Traducción copiada. Vuelve a Discord y pulsa Ctrl+V.')
    def save_prefs(self):
        try: save_settings(self.settings_path,{'auto_select':self.auto_select.get(),'tray_on_close':self.tray_on_close.get(),'glossary':self.use_glossary.get(),'theme':self.theme.get(),'global_hotkeys':self.global_hotkeys.get(),'check_updates':self.check_updates.get()})
        except OSError as e: self.status.set('No se pudo guardar la configuración: '+str(e))
    def toggle_startup(self):
        try: win.startup(self.autostart.get())
        except OSError as e:
            self.autostart.set(not self.autostart.get()); messagebox.showerror('Inicio automático',str(e))
    def init_tray(self):
        try:
            import pystray
            icon=make_icon(64)
            self.tray=pystray.Icon('wme_translator',icon,'WME Discord Translator',menu=pystray.Menu(pystray.MenuItem('Abrir',lambda:self.events.put(('show',None)),default=True),pystray.MenuItem('Salir',lambda:self.events.put(('exit',None)))))
            self.tray.run_detached()
        except Exception as e:
            self.tray=None; self.status.set('Bandeja no disponible: '+str(e))
    def show(self):
        self.root.deiconify(); self.root.lift()
    def hide(self):
        if self.tray: self.root.withdraw()
        else: self.root.iconify()
    def edit_glossary(self):
        if self.glossary_window is not None and self.glossary_window.winfo_exists():
            self.glossary_window.lift(); return
        def saved():
            self.glossary_revision+=1
            self.invalidate()
            self.status.set('Glosario guardado. Traduce de nuevo para aplicar los cambios.')
        try:
            editor=GlossaryEditor(self.root,self.glossary_path,self.palette,saved)
            self.glossary_window=editor.dialog
        except (ValueError,OSError) as exc:
            messagebox.showerror('Glosario',f'No se pudo abrir el glosario. {exc}',parent=self.root)

    def shortcut(self,direction):
        if self.busy or self.pending: return
        self.origin=None; self.replace_button.config(state='disabled')
        if not self.auto_select.get():
            self.show()
            if self.paste(): self.direction.set(direction); self.start()
            return
        hwnd=win.foreground()
        self.pending=True
        def released(deadline):
            if win.foreground()!=hwnd or time.monotonic()>deadline:
                self.pending=False; self.show(); self.status.set('Selección no capturada. Copia manualmente y pulsa Traducir.'); return
            if not win.modifiers_released(): self.root.after(30,lambda:released(deadline)); return
            seq=win.sequence(); win.chord('C'); self.root.after(50,lambda:read(seq,time.monotonic()+1.5))
        def read(seq,deadline):
            if win.foreground()==hwnd and win.sequence()!=seq:
                try: value=self.root.clipboard_get()
                except tk.TclError: value=''
                if value.strip():
                    self.pending=False; self.show(); self.set_text(self.source,value); self.direction.set(direction); self.origin=(hwnd,value,direction); self.start(); return
            if time.monotonic()<deadline and win.foreground()==hwnd: self.root.after(50,lambda:read(seq,deadline)); return
            self.pending=False; self.show(); self.status.set('No se detectó texto nuevo. Selecciona texto o copia manualmente.');
        released(time.monotonic()+2)
    def replace_original(self):
        if self.busy or self.pending or not self.origin: return
        if self.valid_for!=self.snapshot(): return
        hwnd,original,direction=self.origin
        result=self.output.get('1.0','end-1c')
        if not result.strip() or direction!='es-en' or self.source.get('1.0','end-1c')!=original: return
        if not messagebox.askyesno('Pegar traducción','Solo se pegará si la ventana original sigue activa y el texto seleccionado coincide. Asegúrate de que es un borrador editable. No se enviará el mensaje.'): return
        self.pending=True; self.root.iconify()
        def fail():
            self.pending=False; self.show(); self.status.set('No se pudo verificar el destino. Usa Copiar traducción y pega manualmente.')
        def begin():
            if not win.focus(hwnd): fail(); return
            seq=win.sequence(); win.chord('C'); self.root.after(80,lambda:verify(seq,time.monotonic()+1.5))
        def verify(seq,deadline):
            if win.foreground()!=hwnd: fail(); return
            if win.sequence()==seq:
                if time.monotonic()<deadline: self.root.after(50,lambda:verify(seq,deadline))
                else: fail()
                return
            try: selected=self.root.clipboard_get()
            except tk.TclError: fail(); return
            if selected!=original: fail(); return
            self.root.clipboard_clear(); self.root.clipboard_append(result); self.root.update_idletasks()
            if win.foreground()!=hwnd: fail(); return
            win.chord('V'); self.pending=False; self.origin=None; self.replace_button.config(state='disabled'); self.status.set('Traducción pegada. Revisa antes de enviar.')
        self.root.after(180,begin)
    def poll(self):
        now=time.monotonic()
        if self.theme.get()=='auto' and now>=self.next_theme_check:
            self.next_theme_check=now+2.0
            self.refresh_theme()
        try:
            while True:
                kind,data=self.events.get_nowait()
                if kind=='hotkeys':
                    generation,data=data
                    if generation!=self.hotkey_generation: continue
                    labels={1:'Ctrl+Alt+1 → español',2:'Ctrl+Alt+2 → inglés',3:'Ctrl+Alt+3 → automático'}
                    self.hotstatus.set(' · '.join(labels[i] for i in data) if len(data)==3 else 'Atajos activos: '+(', '.join(labels[i] for i in data) or 'ninguno')+'. Los demás están ocupados.')
                elif kind=='shortcut':
                    generation,direction=data
                    if generation==self.hotkey_generation and self.global_hotkeys.get(): self.shortcut(direction)
                elif kind=='launcher_ready':
                    self.launcher_building=False
                    name,created=data
                    self.launcher_status.set('Listo: '+name)
                    if created and not self.busy and not self.source.get('1.0','end-1c').strip():
                        self.status.set('Ejecutable disponible en la carpeta del traductor.')
                elif kind=='launcher_error':
                    self.launcher_building=False
                    self.launcher_status.set('No se pudo crear el ejecutable. '+data)
                    LOGGER.warning('No se pudo generar el lanzador nativo')
                elif kind=='update_checked':
                    self.update_checking=False
                    release,manual=data
                    self.update_release=release
                    if release is None:
                        self.update_status.set('Tienes la versión más reciente ('+VERSION+').')
                        self.update_banner.grid_remove()
                    else:
                        self.update_status.set('Disponible la versión '+release.version+'.')
                        self.update_notice_text.set('Nueva versión '+release.version)
                        self.update_action_text.set('Ver actualización')
                        self.update_banner.grid()
                        if manual: self.open_update()
                elif kind=='update_ready':
                    self.update_downloading=False; self.update_stage=data
                    self.update_status.set('Descarga verificada. Lista para instalar.')
                    self.update_notice_text.set('Actualización lista')
                    self.update_action_text.set('Instalar…')
                    self.refresh_update_dialog()
                elif kind=='update_error':
                    message,manual,operation=data
                    self.update_checking=False; self.update_downloading=False
                    self.update_status.set(message)
                    self.refresh_update_dialog()
                    if manual and operation=='check':
                        messagebox.showwarning('Actualizaciones',message,parent=self.settings_window if self.settings_window and self.settings_window.winfo_exists() else self.root)
                elif kind=='show': self.show()
                elif kind=='exit': self.close(); return
                elif kind in ('done','error','anomaly','detection'):
                    self.busy=False; self.translate_button.config(state='normal'); self.progress.stop(); self.progress.grid_remove(); self.activity.set('En espera')
                    if kind=='done':
                        result,fallback,resolved,snapshot=data
                        original,requested,_,_=snapshot
                        if self.snapshot()!=snapshot:
                            self.origin=None; self.status.set('Cambió el texto, el idioma o el glosario. Pulsa Traducir de nuevo.'); continue
                        self.valid_for=snapshot
                        self.set_text(self.output,result); self.update_languages(resolved); self.activity.set('Traducción lista')
                        if self.origin and self.origin[1:]==(original,requested) and self.direction.get()==requested:
                            self.origin=(self.origin[0],original,resolved)
                        else: self.origin=None
                        self.refresh_output_actions()
                        label='Inglés → Español' if resolved=='en-es' else 'Español → Inglés'
                        self.status.set(('Detectado: ' if requested=='auto' else '')+label+' · '+('Revisa la fluidez: se han protegido términos por fragmentos.' if fallback else 'Traducción lista. Revisa y copia cuando quieras.'))
                    elif kind=='detection': self.activity.set('Revisar'); self.status.set(data)
                    elif kind=='anomaly': self.activity.set('Revisar'); self.status.set('Traducción rechazada: '+data+'. Consulta Depuración y comprueba la versión del modelo.')
                    else: self.activity.set('Revisar'); self.status.set('Error: '+data+' | Consulta Depuración.')
        except queue.Empty: pass
        self.poll_after=self.root.after(100,self.poll)
    def close(self):
        LOGGER.info('Cierre de la aplicación')
        if getattr(self,'poll_after',None):
            self.root.after_cancel(self.poll_after)
        if getattr(self,'update_after',None):
            self.root.after_cancel(self.update_after)
        if getattr(self,'launcher_after',None):
            self.root.after_cancel(self.launcher_after)
        if self.update_stage and not self.update_launching:
            shutil.rmtree(self.update_stage,ignore_errors=True)
        if not self.busy: self.motor.close()
        if self.hotkeys: self.hotkeys.close()
        if self.tray: self.tray.stop()
        self.root.destroy()

if __name__=='__main__':
    # Prevent two copies fighting for global shortcuts or startup settings.
    mutex=None
    if sys.platform=='win32':
        kernel=ctypes.WinDLL('kernel32',use_last_error=True)
        kernel.CreateMutexW.argtypes=[ctypes.c_void_p,wintypes.BOOL,wintypes.LPCWSTR]
        kernel.CreateMutexW.restype=wintypes.HANDLE
        mutex=kernel.CreateMutexW(None,False,'Local\\WME_Discord_Translator')
        if mutex and ctypes.get_last_error()==183:
            if '--tray' not in sys.argv:
                ctypes.windll.user32.MessageBoxW(None,'El traductor ya está abierto. Busca su icono junto al reloj.','WME Discord Translator',0)
            sys.exit(0)
    if sys.platform=='win32':
        try:
            fn=ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID
            fn.argtypes=[wintypes.LPCWSTR]
            fn.restype=ctypes.c_long
            fn('konker609.WME.DiscordTranslator')
        except (AttributeError,OSError):
            pass
    root=tk.Tk(); App(root); root.mainloop()
