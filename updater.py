"""Small, opt-in updater for the public WME Discord Translator repository.

No third-party dependencies, no user data is sent. Only the application's
managed files can be replaced; the current version stays available as backup.
"""
from __future__ import annotations

import argparse
import ast
import ctypes
import hashlib
import io
import json
import os
from pathlib import Path
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import time
import urllib.request
import zipfile
from dataclasses import dataclass

BASE = "https://raw.githubusercontent.com/konker609/WME-Discord-Translator/main/"
MANIFEST_URL = BASE + "updates/latest.json"
LIMIT = 5 * 1024 * 1024
MANIFEST_LIMIT = 32 * 1024
PREFIX = "WME_Discord_Translator/"
# The application owns only these non-code files. Never overwrite user JSON,
# .venv, the Argos models, backups, logs, or arbitrary archive paths.
STATIC_FILES = frozenset({
    "Abrir.bat", "Instalar.bat", "Actualizar_detector.bat",
    "LEEME.txt", "requirements.txt", "glosario.predeterminado.json",
})
REQUIRED = STATIC_FILES | {
    "app.py", "version.py", "updater.py", "appearance.py", "preferences.py", "launcher.py", "native_launcher.py", "brand_icon.py",
    "engine.py", "motor_local.py", "language_detection.py", "diagnostics.py",
    "glossary_editor.py", "setup_models.py", "win_tools.py",
}
CODE_NAME = re.compile(r"[A-Za-z_][A-Za-z0-9_]*\.py\Z")
VERSION_RE = re.compile(r"(0|[1-9][0-9]{0,5})\.(0|[1-9][0-9]{0,5})\.(0|[1-9][0-9]{0,5})\Z")
MUTEX = "Local\\WME_Discord_Translator"


class UpdateError(Exception):
    pass


class RestoreError(UpdateError):
    pass


def version_key(value):
    if not isinstance(value, str) or not VERSION_RE.fullmatch(value):
        raise UpdateError("Número de versión no válido.")
    return tuple(map(int, value.split(".")))


@dataclass(frozen=True)
class Release:
    version: str
    sha256: str
    size: int
    notes: str

    @property
    def url(self):
        return BASE + "updates/WME_Discord_Translator_v" + self.version + "_completo.zip"


def parse_manifest(raw: bytes) -> Release:
    try:
        data = json.loads(raw.decode("utf-8"))
        if not isinstance(data, dict) or type(data.get("schema")) is not int or data["schema"] != 1:
            raise UpdateError("Formato de actualización no compatible.")
        release = Release(data["version"], data["sha256"], data["size"], data["notes"])
        version_key(release.version)
        if not isinstance(release.sha256, str) or not re.fullmatch(r"[a-f0-9]{64}", release.sha256):
            raise UpdateError("Huella del paquete no válida.")
        if type(release.size) is not int or not 1 <= release.size <= LIMIT:
            raise UpdateError("Tamaño del paquete no permitido.")
        if not isinstance(release.notes, str) or len(release.notes) > 4000:
            raise UpdateError("Notas de versión no válidas.")
        return release
    except (UnicodeError, ValueError, TypeError, KeyError) as exc:
        raise UpdateError("No se pudo interpretar la información de actualización.") from exc


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise UpdateError("No se permiten redirecciones en las actualizaciones.")


def fetch(url, limit):
    if not url.startswith(BASE):
        raise UpdateError("Origen de actualización no permitido.")
    request = urllib.request.Request(url, headers={"User-Agent": "WME-Discord-Translator-Updater/1", "Cache-Control":"no-cache"})
    opener = urllib.request.build_opener(NoRedirect())
    try:
        with opener.open(request, timeout=12) as res:
            if res.geturl() != url:
                raise UpdateError("Origen de actualización cambiado.")
            length = res.headers.get("Content-Length")
            if length and int(length) > limit:
                raise UpdateError("Descarga demasiado grande.")
            chunks=[]; count=0; deadline=time.monotonic()+30
            while True:
                chunk=res.read(min(65536,limit+1-count))
                if not chunk: break
                count+=len(chunk)
                if count>limit or time.monotonic()>deadline:
                    raise UpdateError("Descarga demasiado grande o demasiado lenta.")
                chunks.append(chunk)
            return b"".join(chunks)
    except UpdateError:
        raise
    except (OSError,ValueError) as exc:
        raise UpdateError("No se pudo conectar con GitHub. Comprueba Internet e inténtalo más tarde.") from exc


def check_update(current, downloader=fetch):
    release=parse_manifest(downloader(MANIFEST_URL,MANIFEST_LIMIT))
    return release if version_key(release.version)>version_key(current) else None


def read_version(source):
    try:
        tree=ast.parse(source)
        for node in tree.body:
            if isinstance(node,ast.Assign) and any(isinstance(t,ast.Name) and t.id=="VERSION" for t in node.targets):
                val=ast.literal_eval(node.value)
                version_key(val)
                return val
    except (SyntaxError, ValueError, TypeError):
        pass
    raise UpdateError("No se pudo verificar la versión del código.")


def verified_files(blob, release, root):
    root=Path(root)
    if len(blob)!=release.size or hashlib.sha256(blob).hexdigest()!=release.sha256:
        raise UpdateError("La descarga no coincide con la huella SHA-256 publicada.")
    result={}; seen=set(); total=0
    try:
        with zipfile.ZipFile(io.BytesIO(blob)) as archive:
            if len(archive.infolist())>128:
                raise UpdateError("El paquete contiene demasiados archivos.")
            for info in archive.infolist():
                if info.is_dir() and info.filename==PREFIX: continue
                if not info.filename.startswith(PREFIX):
                    raise UpdateError("Ruta de archivo no permitida.")
                name=info.filename.removeprefix(PREFIX)
                reserved=re.fullmatch(r'(?:con|prn|aux|nul|com[1-9]|lpt[1-9])',name.split('.')[0],re.IGNORECASE)
                if reserved or (name not in STATIC_FILES and not CODE_NAME.fullmatch(name)) or name.casefold() in seen:
                    raise UpdateError("Archivo no permitido o duplicado: "+name)
                if info.is_dir() or stat.S_ISLNK(info.external_attr>>16):
                    raise UpdateError("Enlace o carpeta no permitidos.")
                total+=info.file_size
                if total>LIMIT or info.file_size>LIMIT:
                    raise UpdateError("Paquete descomprimido demasiado grande.")
                seen.add(name.casefold())
                result[name]=archive.read(info)
        if not REQUIRED.issubset(result):
            raise UpdateError("Faltan archivos necesarios en el paquete.")
        if read_version(result["version.py"].decode("utf-8-sig"))!=release.version:
            raise UpdateError("La versión del paquete no coincide con la publicada.")
        current=read_version((root/"version.py").read_text(encoding="utf-8-sig"))
        if version_key(release.version)<=version_key(current):
            raise UpdateError("No se permite reinstalar una versión igual o anterior.")
        if result["requirements.txt"].decode("utf-8-sig").splitlines()!=(root/"requirements.txt").read_text(encoding="utf-8-sig").splitlines():
            raise UpdateError("La versión necesita otras dependencias; requiere una instalación completa.")
        for name, data in result.items():
            dest=root/name
            if dest.is_symlink() or (dest.exists() and not dest.is_file()):
                raise UpdateError("Destino no permitido: "+name)
            if name.endswith(".py"):
                compile(data,name,"exec")
        return result
    except (OSError, SyntaxError, UnicodeError, zipfile.BadZipFile, RuntimeError) as exc:
        raise UpdateError("Paquete de actualización no válido: "+str(exc)) from exc


def prepare_update(root, release, downloader=fetch):
    root=Path(root).resolve()
    blob=downloader(release.url,release.size)
    verified_files(blob,release,root)
    parent=root/".updates"
    parent.mkdir(exist_ok=True)
    stage=Path(tempfile.mkdtemp(prefix="stage-",dir=parent))
    try:
        (stage/"package.zip").write_bytes(blob)
        (stage/"release.json").write_text(json.dumps({"schema":1,**release.__dict__}),encoding="utf-8")
        # Run the already trusted updater from staging, not newly downloaded code.
        shutil.copy2(Path(__file__),stage/"apply_helper.py")
        return stage
    except Exception:
        shutil.rmtree(stage,ignore_errors=True)
        raise


def install_update(root, stage):
    """Call only after the app has closed; restore original files on failure."""
    root=Path(root).resolve()
    stage=Path(stage).resolve()
    if stage.parent!=root/".updates" or not stage.name.startswith("stage-"):
        raise UpdateError("Carpeta temporal no válida.")
    release=parse_manifest((stage/"release.json").read_bytes())
    files=verified_files((stage/"package.zip").read_bytes(),release,root)
    current=read_version((root/"version.py").read_text(encoding="utf-8-sig"))
    backup=Path(tempfile.mkdtemp(prefix=f"backup-{current}-",dir=root/".updates"))
    new=stage/"new"
    new.mkdir()
    existing=set()
    changed=[]
    try:
        # Everything must stage and back up successfully before any replacement.
        for name,data in files.items():
            dest=root/name
            (new/name).write_bytes(data)
            if dest.exists():
                shutil.copy2(dest,backup/name)
                existing.add(name)
        (backup/"restore.json").write_text(json.dumps({"previous":current,"files":sorted(files),"existing":sorted(existing)}),encoding="utf-8")
        # Publish version last; keep a copy of the old updater until all the
        # other application files are in place.
        order=sorted(files,key=lambda n:(n=="version.py",n=="updater.py",n))
        for name in order:
            os.replace(new/name,root/name)
            changed.append(name)
        return backup
    except Exception as exc:
        errors=[]
        for name in reversed(changed):
            dest=root/name
            try:
                if name in existing:
                    temp=stage/"restore.tmp"
                    shutil.copy2(backup/name,temp)
                    os.replace(temp,dest)
                else:
                    dest.unlink(missing_ok=True)
            except OSError as err:
                errors.append(str(err))
        if errors:
            raise RestoreError(f"Actualización incompleta; restaura los archivos desde {backup}.") from exc
        raise UpdateError(f"La actualización falló y se restauraron los archivos anteriores. Copia: {backup}") from exc


def launch_helper(root, stage, parent_pid, executable):
    root=Path(root).resolve()
    stage=Path(stage).resolve()
    if stage.parent!=root/".updates" or not stage.name.startswith("stage-"):
        raise UpdateError("Carpeta temporal no válida.")
    return subprocess.Popen([executable,str(stage/"apply_helper.py"),"--apply",str(root),str(stage),str(parent_pid)],
                            cwd=str(root),close_fds=True)


def wait_parent(pid):
    if sys.platform=="win32":
        from ctypes import wintypes
        k=ctypes.WinDLL("kernel32",use_last_error=True)
        k.OpenProcess.argtypes=[wintypes.DWORD,wintypes.BOOL,wintypes.DWORD]
        k.OpenProcess.restype=wintypes.HANDLE
        k.WaitForSingleObject.argtypes=[wintypes.HANDLE,wintypes.DWORD]
        k.WaitForSingleObject.restype=wintypes.DWORD
        k.CloseHandle.argtypes=[wintypes.HANDLE]
        handle=k.OpenProcess(0x00100000,False,pid)
        if not handle:
            if ctypes.get_last_error()==87: return
            raise UpdateError("No se pudo comprobar el cierre del traductor.")
        try:
            if k.WaitForSingleObject(handle,30000)!=0:
                raise UpdateError("El traductor no se cerró en el tiempo previsto.")
        finally:
            k.CloseHandle(handle)
    else:
        deadline=time.monotonic()+30
        while time.monotonic()<deadline:
            try: os.kill(pid,0)
            except ProcessLookupError: return
            time.sleep(.15)
        raise UpdateError("El traductor no se cerró en el tiempo previsto.")


def acquire_update_lock():
    """Prevent accidentally opening another Windows instance mid-update."""
    if sys.platform!="win32": return None
    from ctypes import wintypes
    k=ctypes.WinDLL("kernel32",use_last_error=True)
    k.CreateMutexW.argtypes=[ctypes.c_void_p,wintypes.BOOL,wintypes.LPCWSTR]
    k.CreateMutexW.restype=wintypes.HANDLE
    k.CloseHandle.argtypes=[wintypes.HANDLE]
    ctypes.set_last_error(0)
    handle=k.CreateMutexW(None,False,MUTEX)
    if not handle:
        raise UpdateError("No se pudo reservar el traductor para actualizar.")
    if ctypes.get_last_error()==183:
        k.CloseHandle(handle)
        raise UpdateError("El traductor está abierto. Ciérralo e inténtalo de nuevo.")
    return k,handle


def helper_main(root,stage,pid):
    root=Path(root).resolve()
    mutex=None
    restart=False
    try:
        wait_parent(pid)
        mutex=acquire_update_lock()
        restart=True
        backup=install_update(root,stage)
        message="Actualización instalada correctamente. Copia anterior: "+str(backup)
    except Exception as exc:
        if isinstance(exc,RestoreError): restart=False
        message="No se pudo actualizar: "+str(exc)
        if sys.platform=="win32":
            ctypes.windll.user32.MessageBoxW(None,message,"WME Discord Translator",0x10)
        else:
            print(message,file=sys.stderr)
    finally:
        try:
            (root/"actualizacion.log").write_text(message+"\n",encoding="utf-8")
        except OSError: pass
        if mutex is not None: mutex[0].CloseHandle(mutex[1])
        if restart:
            subprocess.Popen([sys.executable,str(root/"app.py")],cwd=str(root),close_fds=True)
        # Keep the backup; remove only our own download and stage.
        stage=Path(stage).resolve()
        if stage.parent==root/".updates" and stage.name.startswith("stage-"):
            shutil.rmtree(stage,ignore_errors=True)


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--apply",nargs=3,metavar=("ROOT","STAGE","PID"),required=True)
    args=parser.parse_args()
    helper_main(args.apply[0],args.apply[1],int(args.apply[2]))
