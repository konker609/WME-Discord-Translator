"""Create the optional lightweight Windows launcher using the local framework.

The generated EXE only launches this app. It contains no models, Python,
credentials or network code. The BAT remains the universal fallback.
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
from pathlib import Path
import subprocess
import sys
import tempfile

from brand_icon import write_ico

EXE_NAME = "WME Discord Translator.exe"
MARKER_NAME = ".wme_native_launcher.json"

CS_SOURCE = r'''
using System;
using System.IO;
using System.Diagnostics;
using System.Security.Cryptography;
using System.Windows.Forms;
using System.Reflection;

[assembly: AssemblyTitle("WME Discord Translator")]
[assembly: AssemblyDescription("Lanzador del traductor local EN-ES")]
[assembly: AssemblyProduct("WME Discord Translator")]
[assembly: AssemblyCompany("konker609")]
[assembly: AssemblyVersion("1.0.0.0")]
[assembly: AssemblyFileVersion("1.0.0.0")]

internal static class Launcher {
    private static bool Ready(string folder) {
        try {
            string marker = Path.Combine(folder, ".venv", ".wme_ready");
            string req = Path.Combine(folder, "requirements.txt");
            if (!File.Exists(marker) || !File.Exists(req)) return false;
            using (SHA256 h = SHA256.Create()) {
                string hash = BitConverter.ToString(h.ComputeHash(File.ReadAllBytes(req))).Replace("-", "").ToLowerInvariant();
                return String.Equals(hash, File.ReadAllText(marker).Trim(), StringComparison.OrdinalIgnoreCase);
            }
        } catch (Exception) { return false; }
    }

    [STAThread]
    public static int Main(string[] args) {
        // Used only by the builder to verify that Windows can start the EXE.
        if (args.Length == 1 && args[0] == "--probe") return 0;
        string folder = AppDomain.CurrentDomain.BaseDirectory;
        string app = Path.Combine(folder, "app.py");
        string bat = Path.Combine(folder, "Abrir.bat");
        string pythonw = Path.Combine(folder, ".venv", "Scripts", "pythonw.exe");
        try {
            if (!File.Exists(app) || !File.Exists(bat))
                throw new FileNotFoundException("El ejecutable debe estar en la carpeta del traductor.");
            ProcessStartInfo info;
            if (File.Exists(pythonw) && Ready(folder)) {
                info = new ProcessStartInfo(pythonw, "\""+app+"\"");
                info.UseShellExecute = false;
                info.CreateNoWindow = true;
            } else {
                // Initial/incomplete environment: use the same verified
                // setup path as Abrir.bat, showing progress when necessary.
                info = new ProcessStartInfo(bat);
                info.UseShellExecute = true;
            }
            info.WorkingDirectory = folder;
            Process p = Process.Start(info);
            if (p != null) p.Dispose();
            return 0;
        } catch (Exception e) {
            MessageBox.Show("No se pudo abrir el traductor.\n"+e.Message+"\nPuedes utilizar Abrir.bat.",
                "WME Discord Translator", MessageBoxButtons.OK, MessageBoxIcon.Error);
            return 1;
        }
    }
}
'''


class LauncherBuildError(Exception):
    pass


def source_fingerprint():
    # Keep a versioned icon fingerprint as well as the launcher code.
    from brand_icon import make_icon
    return hashlib.sha256(CS_SOURCE.encode("utf-8")+make_icon(256).tobytes()).hexdigest()


def file_sha(path):
    h=hashlib.sha256()
    with Path(path).open("rb") as f:
        for chunk in iter(lambda:f.read(65536),b""): h.update(chunk)
    return h.hexdigest()


def get_compiler(windows_dir=None):
    """Use only the .NET Framework compiler installed by Windows."""
    if windows_dir is None:
        windows_dir=os.environ.get("WINDIR") or os.environ.get("SystemRoot")
    if not windows_dir:
        raise LauncherBuildError("No se encuentra la carpeta de Windows.")
    base=Path(windows_dir)/"Microsoft.NET"
    for arch in ("Framework64","Framework"):
        candidate=base/arch/"v4.0.30319"/"csc.exe"
        if candidate.is_file(): return candidate
    raise LauncherBuildError("El compilador de .NET Framework no está disponible. Puedes seguir usando Abrir.bat.")


def is_pe(path):
    """Basic header sanity check, followed by a real --probe on Windows."""
    try:
        with Path(path).open("rb") as f:
            if f.read(2)!=b"MZ": return False
            f.seek(0x3c)
            offset=int.from_bytes(f.read(4),"little")
            if offset<64 or offset>8*1024*1024: return False
            f.seek(offset)
            return f.read(4)==b"PE\0\0"
    except OSError:
        return False


def compiler_command(compiler, source, icon, target):
    return [str(compiler),"/nologo","/optimize+","/target:winexe","/platform:anycpu",
            "/reference:System.Windows.Forms.dll","/win32icon:"+str(icon),"/out:"+str(target),str(source)]


def read_marker(root):
    try:
        data=json.loads((root/".venv"/MARKER_NAME).read_text(encoding="utf-8"))
        return data if isinstance(data,dict) else {}
    except (OSError,ValueError):
        return {}


def existing_launcher(root):
    root=Path(root)
    target=root/EXE_NAME
    if not target.is_file() or target.is_symlink(): return False
    marker=read_marker(root)
    return (marker.get("source")==source_fingerprint()
            and marker.get("sha256")==file_sha(target) and is_pe(target))


def create_launcher(root, *, compiler=None, runner=None):
    """Build and test in a staging directory; never replace an unknown EXE."""
    root=Path(root).resolve()
    target=root/EXE_NAME
    marker_file=root/".venv"/MARKER_NAME
    fingerprint=source_fingerprint()
    expected_previous=None
    if target.exists() or target.is_symlink():
        marker=read_marker(root)
        if target.is_symlink() or not target.is_file() or marker.get("sha256")!=file_sha(target):
            raise LauncherBuildError("Ya existe un ejecutable que no se reconoce como propio. No se ha sobrescrito.")
        expected_previous=marker["sha256"]
        if marker.get("source")==fingerprint and is_pe(target):
            return target
    if compiler is None:
        if sys.platform!="win32":
            raise LauncherBuildError("El ejecutable solo puede generarse desde Windows.")
        compiler=get_compiler()
    if runner is None: runner=subprocess.run
    if not marker_file.parent.is_dir():
        raise LauncherBuildError("No se encuentra el entorno virtual del traductor.")
    with tempfile.TemporaryDirectory(prefix="wme-launcher-",dir=root) as temp:
        temp=Path(temp)
        source=temp/"Launcher.cs"
        source.write_text(CS_SOURCE,encoding="utf-8-sig")
        ico=temp/"Translator.ico"
        write_ico(ico)
        staged=temp/EXE_NAME
        flags=getattr(subprocess,"CREATE_NO_WINDOW",0)
        try:
            result=runner(compiler_command(compiler,source,ico,staged),
                          cwd=str(root),capture_output=True,timeout=45,creationflags=flags)
            if result.returncode or not is_pe(staged):
                details=(result.stdout+result.stderr).decode("utf-8",errors="replace").strip()
                raise LauncherBuildError("No se pudo compilar el lanzador: "+(details[-300:] or "salida no válida"))
            probe=runner([str(staged),"--probe"],cwd=str(root),capture_output=True,timeout=15,creationflags=flags)
            if probe.returncode!=0:
                raise LauncherBuildError("Windows no pudo ejecutar el lanzador de prueba.")
        except (OSError,subprocess.TimeoutExpired) as exc:
            raise LauncherBuildError("No se pudo crear el ejecutable: "+str(exc)) from exc
        record={"source":fingerprint,"sha256":file_sha(staged)}
        # Do not publish a partially built executable. Keep the marker and
        # staging on the same drive, and never touch app data.
        tmp=marker_file.with_suffix(".tmp")
        tmp.write_text(json.dumps(record),encoding="utf-8")
        previous=temp/"previous.exe"
        if target.exists() or target.is_symlink():
            if expected_previous is None or target.is_symlink() or not target.is_file() or file_sha(target)!=expected_previous:
                tmp.unlink(missing_ok=True)
                raise LauncherBuildError("El ejecutable cambió durante la preparación. No se ha sobrescrito.")
            shutil.copy2(target,previous)
        swapped=False
        try:
            os.replace(staged,target)
            swapped=True
            os.replace(tmp,marker_file)
        except OSError:
            if swapped:
                if previous.exists():
                    os.replace(previous,target)
                else:
                    target.unlink(missing_ok=True)
            raise
        finally:
            tmp.unlink(missing_ok=True)
        return target
