"""Palette and ttk styles for the translator. No extra GUI dependencies."""
import sys
import tkinter as tk
from tkinter import ttk, font
from PIL import Image, ImageDraw, ImageTk

PALETTES = {
    'dark': {
        'base': '#111821', 'surface': '#1b2633', 'field': '#151f2b',
        'border': '#344456', 'text': '#eff5fa', 'muted': '#acbbcb',
        'button': '#263547', 'hover': '#35485e', 'selected': '#244957',
        'accent': '#47d4c6', 'accent_hover': '#71e2d6', 'on_accent': '#102723',
        'selection': '#306575', 'on_selection': '#ffffff', 'warn': '#f3c477',
        'disabled': '#8292a4',
    },
    'light': {
        'base': '#f0f3f6', 'surface': '#ffffff', 'field': '#f8fafc',
        'border': '#cbd5df', 'text': '#172b3b', 'muted': '#506477',
        'button': '#e8eef3', 'hover': '#d9e4ed', 'selected': '#d9efed',
        'accent': '#087b73', 'accent_hover': '#08645f', 'on_accent': '#ffffff',
        'selection': '#c0e8e4', 'on_selection': '#143c3c', 'warn': '#875407',
        'disabled': '#758394',
    },
    'graphite': {
        'base': '#202326', 'surface': '#2b3034', 'field': '#24282c',
        'border': '#4c535a', 'text': '#f4f6f7', 'muted': '#bbc3c9',
        'button': '#383f45', 'hover': '#48525b', 'selected': '#355350',
        'accent': '#52d2c2', 'accent_hover': '#82e3d8', 'on_accent': '#102723',
        'selection': '#406965', 'on_selection': '#ffffff', 'warn': '#f3c477',
        'disabled': '#929ba3',
    },
    'midnight': {
        'base': '#0b1124', 'surface': '#151f38', 'field': '#10192e',
        'border': '#374668', 'text': '#ecf3ff', 'muted': '#aebed9',
        'button': '#243454', 'hover': '#34486e', 'selected': '#29496c',
        'accent': '#79baff', 'accent_hover': '#a4d0ff', 'on_accent': '#10223a',
        'selection': '#335989', 'on_selection': '#ffffff', 'warn': '#f3c477',
        'disabled': '#8296b5',
    },
    'black': {
        'base': '#000000', 'surface': '#111111', 'field': '#080808',
        'border': '#424242', 'text': '#f6f6f6', 'muted': '#bdbdbd',
        'button': '#222222', 'hover': '#353535', 'selected': '#193d39',
        'accent': '#47d4c6', 'accent_hover': '#71e2d6', 'on_accent': '#102723',
        'selection': '#315a55', 'on_selection': '#ffffff', 'warn': '#f3c477',
        'disabled': '#888888',
    },
}


def system_theme():
    """Read the Windows app theme without changing the user's settings."""
    if sys.platform == 'win32':
        try:
            import winreg
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                                r'Software\Microsoft\Windows\CurrentVersion\Themes\Personalize') as key:
                value, _ = winreg.QueryValueEx(key, 'AppsUseLightTheme')
                if value in (0, 1):
                    return 'light' if value else 'dark'
        except (OSError, ImportError):
            pass
    return 'dark'


def resolve_theme(name):
    if name == 'auto':
        return 'light' if system_theme() == 'light' else 'dark'
    return name if name in PALETTES else 'dark'


def rounded_controls(root, style, name, p):
    """Nine-slice images preserve rounded corners as real ttk buttons resize.

    ttk still handles focus, disabled/selected states, keyboard activation and
    accessibility semantics; only its paint elements are replaced.
    """
    cache = getattr(root, '_rounded_button_images', {})
    root._rounded_button_images = cache
    # Match the user's configured Tk scaling, including Windows high-DPI.
    scale = max(1.0, min(2.5, float(root.tk.call('tk', 'scaling')) / (96 / 72)))
    radius = max(7, round(11 * scale))
    edge = radius + 2
    size = 2 * edge + 4
    for kind in ('normal', 'primary', 'direction'):
        element = f'WME.{name}.{kind}.rounded'
        key = (name, kind)
        if key not in cache:
            fill = p['accent'] if kind == 'primary' else p['button']
            border = p['accent'] if kind == 'primary' else p['border']
            states = {
                'normal': (fill, border),
                'active': (p['accent_hover'] if kind == 'primary' else p['hover'], border),
                'pressed': (p['accent_hover'] if kind == 'primary' else p['selected'], p['accent']),
                'selected': (p['selected'], p['accent']),
                'focus': (fill, p['accent'] if kind != 'primary' else p['text']),
                'selected_focus': (p['selected'], p['text']),
                'disabled': (p['surface'], p['border']),
            }
            images = {}
            oversample = 3
            for state, (bg, outline) in states.items():
                side = size * oversample
                im = Image.new('RGBA', (side, side), (0, 0, 0, 0))
                draw = ImageDraw.Draw(im)
                draw.rounded_rectangle((oversample//2, oversample//2,
                                        side-1-oversample//2, side-1-oversample//2),
                                       radius=radius*oversample, fill=bg, outline=outline,
                                       width=oversample*(2 if state in ('focus','selected_focus') else 1))
                im=im.resize((size,size),Image.Resampling.LANCZOS)
                images[state]=ImageTk.PhotoImage(im, master=root)
            args = [('disabled',images['disabled'])]
            if kind == 'direction':
                args += [('selected','focus',images['selected_focus']),
                         ('selected',images['selected'])]
            args += [('pressed',images['pressed']),('focus',images['focus']),
                     ('active',images['active'])]
            style.element_create(element,'image',images['normal'],*args,
                                 border=edge, sticky='nsew', padding=2)
            cache[key]=images
        sty = {'normal':'TButton','primary':'Primary.TButton',
               'direction':'Direction.TRadiobutton'}[kind]
        prefix='Radiobutton' if kind=='direction' else 'Button'
        layout=[(element,{'sticky':'nsew','children':[
            (prefix+'.padding',{'sticky':'nsew','children':[
                (prefix+'.label',{'sticky':'nsew'})]})]})]
        style.layout(sty,layout)
        if kind=='normal':
            style.layout('Surface.TButton',layout)

    # Real checkbutton semantics with a switch-shaped indicator.
    toggle = f'WME.{name}.switch'
    if (name,'switch') not in cache:
        images={}
        for selected in (False, True):
            for focused in (False,True):
                w,h=round(40*scale),round(21*scale)
                factor=3
                im=Image.new('RGBA',(w*factor,h*factor))
                draw=ImageDraw.Draw(im)
                fill=p['accent'] if selected else p['button']
                outline=p['text'] if focused else (p['accent'] if selected else p['border'])
                draw.rounded_rectangle((1,1,w*factor-2,h*factor-2),radius=h*factor//2,
                                       fill=fill,outline=outline,width=factor)
                d=(h-6)*factor
                x=(w*factor-d-3*factor) if selected else 3*factor
                y=(h*factor-d)//2
                draw.ellipse((x,y,x+d,y+d),fill=p['on_accent'] if selected else p['muted'])
                # Accessibility: I (on) and O (off) remain visible without color.
                cx=w*factor-x-d/2
                cy=h*factor/2
                mark=round(4.5*scale*factor)
                stroke=max(factor,round(1.6*scale*factor))
                if selected:
                    draw.line((round(cx),round(cy-mark),round(cx),round(cy+mark)),
                              fill=p['on_accent'],width=stroke)
                else:
                    draw.ellipse((round(cx-mark),round(cy-mark),round(cx+mark),round(cy+mark)),
                                 outline=p['text'],width=stroke)
                images[(selected,focused)]=ImageTk.PhotoImage(im.resize((w,h),Image.Resampling.LANCZOS),master=root)
        style.element_create(toggle,'image',images[(False,False)],
                             ('selected','focus',images[(True,True)]),
                             ('selected',images[(True,False)]),
                             ('focus',images[(False,True)]),sticky='w')
        cache[(name,'switch')]=images
    style.layout('Switch.TCheckbutton',[('Checkbutton.padding',{'sticky':'nswe','children':[
        (toggle,{'side':'left','sticky':'w'}),
        ('Checkbutton.label',{'side':'left','sticky':'w'})]})])
    style.configure('Switch.TCheckbutton',padding=(4,4),background=p['base'],foreground=p['text'])



def apply_palette(root, name):
    """Update named styles, including open dialogs, and native Text widgets."""
    name = resolve_theme(name)
    p = PALETTES[name]
    style = ttk.Style(root)
    style.theme_use('clam')
    family = 'Segoe UI' if 'Segoe UI' in font.families(root) else 'DejaVu Sans'
    default = (family, 10)
    style.configure('.', font=default, background=p['base'], foreground=p['text'],
                    bordercolor=p['border'], lightcolor=p['border'], darkcolor=p['border'],
                    troughcolor=p['base'], fieldbackground=p['field'], focuscolor=p['accent'])
    style.configure('TFrame', background=p['base'])
    style.configure('Card.TFrame', background=p['surface'], bordercolor=p['border'],
                    relief='solid', borderwidth=1)
    style.configure('Surface.TFrame', background=p['surface'])
    style.configure('TLabel', background=p['base'], foreground=p['text'])
    style.configure('Title.TLabel', font=(family, 20, 'bold'))
    style.configure('CompactTitle.TLabel',font=(family,16,'bold'))
    style.configure('Muted.TLabel', foreground=p['muted'])
    style.configure('Section.TLabel', font=(family, 11, 'bold'))
    style.configure('Card.TLabel', background=p['surface'], font=(family, 12, 'bold'))
    style.configure('CardMuted.TLabel', background=p['surface'], foreground=p['muted'])
    style.configure('Accent.TLabel', foreground=p['accent'])
    style.configure('Warning.TLabel', foreground=p['warn'])
    style.configure('TButton', background=p['base'], foreground=p['text'], padding=(13, 7),
                    borderwidth=1, relief='flat')
    style.map('TButton', background=[],
              foreground=[('disabled', p['disabled'])], bordercolor=[('focus', p['accent'])])
    style.configure('Surface.TButton',background=p['surface'])
    style.configure('Primary.TButton', background=p['base'], foreground=p['on_accent'],
                    font=(family, 10, 'bold'), padding=(24, 9), borderwidth=1, relief='flat')
    style.map('Primary.TButton', background=[],
              foreground=[('disabled', p['disabled']), ('!disabled', p['on_accent'])],
              bordercolor=[('focus', p['text'])])
    # A segmented selection still behaves like a real group of radiobuttons.
    style.configure('Direction.TRadiobutton', background=p['base'], foreground=p['muted'],
                    padding=(13, 8), relief='flat', borderwidth=1)
    style.map('Direction.TRadiobutton',
              background=[],
              foreground=[('selected', p['text']), ('active', p['text'])],
              bordercolor=[('focus', p['accent']), ('selected', p['accent'])])
    rounded_controls(root,style,name,p)
    style.configure('TCheckbutton', background=p['base'], foreground=p['text'],
                    indicatorcolor=p['field'], indicatorsize=15, padding=(3, 5))
    style.map('TCheckbutton', background=[('active', p['base'])],
              foreground=[('disabled', p['disabled'])],
              indicatorcolor=[('selected', p['accent']), ('!selected', p['field'])])
    style.configure('TRadiobutton', indicatorcolor=p['field'], padding=5)
    style.map('TRadiobutton', background=[('active', p['base'])],
              indicatorcolor=[('selected', p['accent']), ('!selected', p['field'])])
    style.configure('TEntry', fieldbackground=p['field'], foreground=p['text'],
                    insertcolor=p['text'], padding=8)
    style.configure('TCombobox', fieldbackground=p['field'], foreground=p['text'],
                    background=p['button'], arrowcolor=p['text'], padding=6)
    style.map('TCombobox', fieldbackground=[('readonly', p['field'])],
              selectbackground=[('readonly', p['field'])], selectforeground=[('readonly', p['text'])])
    root.option_add('*TCombobox*Listbox.background', p['field'])
    root.option_add('*TCombobox*Listbox.foreground', p['text'])
    root.option_add('*TCombobox*Listbox.selectBackground', p['selection'])
    root.option_add('*TCombobox*Listbox.selectForeground', p['on_selection'])
    style.configure('TScrollbar', background=p['button'], arrowcolor=p['muted'], borderwidth=0)
    style.map('TScrollbar', background=[('active',p['hover'])])
    style.configure('Treeview', background=p['field'], fieldbackground=p['field'],
                    foreground=p['text'], rowheight=30)
    style.map('Treeview', background=[('selected', p['selection'])],
              foreground=[('selected', p['on_selection'])])
    style.configure('Treeview.Heading', background=p['button'], foreground=p['text'],
                    font=(family,10,'bold'), padding=7)
    style.map('Treeview.Heading', background=[('active', p['hover'])])
    style.configure('Horizontal.TProgressbar', background=p['accent'], troughcolor=p['button'],
                    borderwidth=0, thickness=3)
    style.configure('TSeparator', background=p['border'])

    def visit(widget):
        if isinstance(widget, (tk.Tk, tk.Toplevel)):
            widget.configure(background=p['base'])
        if isinstance(widget, tk.Text):
            widget.configure(background=p['field'], foreground=p['text'], insertbackground=p['text'],
                             selectbackground=p['selection'], selectforeground=p['on_selection'],
                             highlightbackground=p['border'], highlightcolor=p['accent'])
        if isinstance(widget, ttk.Combobox):
            # A combobox's list is cached by Tk; update an existing popup too.
            try:
                popdown=widget.tk.call('ttk::combobox::PopdownWindow',str(widget))
                widget.tk.call(str(popdown)+'.f.l','configure','-background',p['field'],
                               '-foreground',p['text'],'-selectbackground',p['selection'],
                               '-selectforeground',p['on_selection'])
            except tk.TclError:
                pass
        for child in widget.winfo_children():
            visit(child)
    visit(root)
    return p
