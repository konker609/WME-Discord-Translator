"""Edit the existing WME glossary without exposing JSON syntax."""
import json
from pathlib import Path
import tkinter as tk
from tkinter import ttk, messagebox
from preferences import validate_glossary

GROUP_LABELS = {
    'Conservar o sustituir en ambos idiomas': 'conservar',
    'Inglés → Español': 'en-es',
    'Español → Inglés': 'es-en',
}


class GlossaryEditor:
    def __init__(self, parent, path, palette, on_saved):
        self.path=Path(path)
        # Keep a staged copy and detect external edits before replacing a file.
        self.original=self.path.read_bytes()
        self.data=validate_glossary(json.loads(self.original.decode('utf-8-sig')))
        self.on_saved=on_saved
        self.dialog=tk.Toplevel(parent)
        self.dialog.title('Glosario Waze')
        self.dialog.geometry('700x560')
        self.dialog.minsize(480,490)
        self.dialog.transient(parent)
        self.dialog.configure(background=palette['base'])
        self.group_label=tk.StringVar(value=next(iter(GROUP_LABELS)))
        self.group=GROUP_LABELS[self.group_label.get()]
        self.key=tk.StringVar()
        self.value=tk.StringVar()
        self.notice=tk.StringVar(value='Selecciona un término o añade uno nuevo.')
        self.selected=None
        self.selected_iid=None
        self.rows={}
        self.dirty=False
        body=ttk.Frame(self.dialog,padding=15)
        body.pack(fill='both',expand=True)
        ttk.Label(body,text='Glosario Waze',style='Title.TLabel').pack(anchor='w')
        ttk.Label(body,text='Personaliza los términos que usa el traductor.',
                  style='Muted.TLabel').pack(anchor='w',pady=(3,12))
        top=ttk.Frame(body)
        top.pack(fill='x',pady=(0,8))
        ttk.Label(top,text='Grupo').pack(side='left',padx=(0,8))
        self.chooser=ttk.Combobox(top,state='readonly',textvariable=self.group_label,values=list(GROUP_LABELS))
        self.chooser.pack(side='left',fill='x',expand=True)
        self.chooser.bind('<<ComboboxSelected>>',self.switch_group)
        table=ttk.Frame(body)
        table.pack(fill='both',expand=True)
        self.tree=ttk.Treeview(table,columns=('source','target'),show='headings',selectmode='browse',height=5)
        self.tree.heading('source',text='Término original')
        self.tree.heading('target',text='Traducción / sustitución')
        self.tree.column('source',width=210,minwidth=100)
        self.tree.column('target',width=210,minwidth=100)
        sc=ttk.Scrollbar(table,orient='vertical',command=self.tree.yview)
        self.tree.configure(yscrollcommand=sc.set)
        sc.pack(side='right',fill='y')
        self.tree.pack(side='left',fill='both',expand=True)
        self.tree.bind('<<TreeviewSelect>>',self.select)
        fields=ttk.Frame(body)
        fields.pack(fill='x',pady=(12,5))
        fields.columnconfigure(0,weight=1)
        fields.columnconfigure(1,weight=1)
        ttk.Label(fields,text='Término original').grid(row=0,column=0,sticky='w')
        ttk.Label(fields,text='Traducción / sustitución').grid(row=0,column=1,sticky='w',padx=(8,0))
        self.key_entry=ttk.Entry(fields,textvariable=self.key)
        self.key_entry.grid(row=1,column=0,sticky='ew',pady=4)
        ttk.Entry(fields,textvariable=self.value).grid(row=1,column=1,sticky='ew',padx=(8,0),pady=4)
        actions=ttk.Frame(body); actions.pack(fill='x')
        ttk.Button(actions,text='Nuevo',command=self.new).pack(side='left')
        ttk.Button(actions,text='Añadir / actualizar',command=self.apply).pack(side='left',padx=6)
        self.delete_button=ttk.Button(actions,text='Eliminar',command=self.delete,state='disabled')
        self.delete_button.pack(side='left')
        ttk.Label(body,textvariable=self.notice,style='Muted.TLabel',wraplength=430).pack(anchor='w',pady=(8,4))
        bottom=ttk.Frame(body); bottom.pack(fill='x',pady=(6,0))
        ttk.Button(bottom,text='Guardar cambios',command=self.save,style='Primary.TButton').pack(side='right')
        ttk.Button(bottom,text='Cancelar',command=self.cancel).pack(side='right',padx=8)
        self.dialog.protocol('WM_DELETE_WINDOW',self.cancel)
        self.reload()

    def reload(self):
        self._reset_fields()
        self.tree.delete(*self.tree.get_children())
        self.rows={}
        for k,v in sorted(self.data[self.group].items(),key=lambda item:item[0].casefold()):
            iid=self.tree.insert('', 'end',values=(k,v))
            self.rows[iid]=(k,v)

    def _reset_fields(self):
        self.selected=None
        self.selected_iid=None
        self.key.set(''); self.value.set('')
        self.tree.selection_remove(*self.tree.selection())
        self.delete_button.configure(state='disabled')
        self.key_entry.focus_set()

    def discard_pending(self):
        return not self.has_pending_fields() or messagebox.askyesno(
            'Glosario','¿Descartar los cambios de los campos que aún no has añadido?',parent=self.dialog)

    def new(self):
        if self.discard_pending():
            self._reset_fields()
            self.notice.set('Escribe un término y su traducción.')

    def select(self,_event=None):
        selection=self.tree.selection()
        if not selection or selection[0]==self.selected_iid: return
        iid=selection[0]
        if iid not in self.rows: return
        if not self.discard_pending():
            if self.selected_iid is not None:
                self.tree.selection_set(self.selected_iid)
            else:
                self.tree.selection_remove(iid)
            return
        k,v=self.rows[iid]
        self.selected=k
        self.selected_iid=iid
        self.key.set(k); self.value.set(v)
        self.delete_button.configure(state='normal')

    def has_pending_fields(self):
        if self.selected is None:
            return bool(self.key.get().strip() or self.value.get().strip())
        return (self.key.get(),self.value.get())!=(self.selected,self.data[self.group].get(self.selected))

    def switch_group(self,_event=None):
        if not self.discard_pending():
            self.group_label.set(next(label for label,key in GROUP_LABELS.items() if key==self.group))
            return
        self.group=GROUP_LABELS[self.group_label.get()]
        self.reload()

    def apply(self):
        k,v=self.key.get().strip(),self.value.get().strip()
        if not k or not v:
            self.notice.set('Escribe un término y su traducción.')
            return False
        group=self.data[self.group]
        if any(existing.casefold()==k.casefold() and existing not in (self.selected,k) for existing in group):
            self.notice.set('Ya existe un término con el mismo texto. Selecciónalo para editarlo.')
            return False
        if k in group and k!=self.selected and not messagebox.askyesno('Glosario',f'¿Actualizar el término «{k}»?',parent=self.dialog):
            return False
        if self.selected is not None and self.selected!=k:
            group.pop(self.selected,None)
        group[k]=v
        self.dirty=True
        self.reload()
        self.notice.set('Cambio preparado. Pulsa Guardar cambios para aplicarlo.')
        return True

    def delete(self):
        if self.selected is None or not self.discard_pending(): return
        self.data[self.group].pop(self.selected,None)
        self.dirty=True
        self.reload()
        self.notice.set('Término eliminado de la lista. Guarda para confirmar.')

    def save(self):
        if self.has_pending_fields() and not self.apply():
            return
        try:
            if self.path.read_bytes()!=self.original:
                raise ValueError('El glosario cambió fuera del editor. Ciérralo y vuelve a abrirlo para evitar perder datos.')
            if self.dirty:
                validate_glossary(self.data)
                tmp=self.path.with_suffix('.tmp')
                tmp.write_text(json.dumps(self.data,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
                tmp.replace(self.path)
                self.on_saved()
        except (ValueError,OSError) as exc:
            messagebox.showerror('Glosario',str(exc),parent=self.dialog)
            return
        self.dialog.destroy()

    def cancel(self):
        if (self.dirty or self.has_pending_fields()) and not messagebox.askyesno('Glosario','¿Cerrar sin guardar los cambios?',parent=self.dialog):
            return
        self.dialog.destroy()
