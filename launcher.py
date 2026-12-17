"""One-time setup and fast, offline launch from the same Windows shortcut."""
from __future__ import annotations

import argparse
import hashlib
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path
import re
import subprocess
import sys


class LaunchError(Exception):
    pass


def requirements_fingerprint(root):
    # The marker follows requirements, not the app version: ordinary code
    # updates must not reinstall dependencies.
    return hashlib.sha256((root / "requirements.txt").read_bytes()).hexdigest()


def dependencies_ready(root):
    """Match the project's simple, explicit requirements without networking."""
    try:
        for line in (root / "requirements.txt").read_text(encoding="utf-8-sig").splitlines():
            line=line.strip()
            if not line or line.startswith("#"):
                continue
            match=re.fullmatch(r"([A-Za-z0-9_.-]+)(==|>=)([0-9]+(?:\.[0-9]+)*)",line)
            if not match:
                # A future requirements syntax must go through pip.
                return False
            name,op,required=match.groups()
            installed=version(name)
            if op=="==":
                if installed!=required: return False
            else:
                if not re.fullmatch(r"[0-9]+(?:\.[0-9]+)*",installed): return False
                a=tuple(map(int,installed.split(".")))
                b=tuple(map(int,required.split(".")))
                n=max(len(a),len(b))
                if a+(0,)*(n-len(a))<b+(0,)*(n-len(b)): return False
        return True
    except (PackageNotFoundError,OSError,ValueError):
        return False


def ensure_glossary(root):
    # Preserve user data. Exclusive creation also protects two concurrent runs.
    path=root/"glosario.json"
    if not path.exists():
        content=(root/"glosario.predeterminado.json").read_bytes()
        try:
            with path.open("xb") as f: f.write(content)
        except FileExistsError: pass


def run_checked(command, root):
    subprocess.run(command,cwd=str(root),check=True)


def models_ready(root, executable):
    # Argos has global user models, independent of this virtualenv.
    script=("import os; "
            "os.environ['ARGOS_DEVICE_TYPE']='cpu'; "
            "os.environ['ARGOS_CHUNK_TYPE']='MINISBD'; "
            "os.environ['ARGOS_MODEL_PROVIDER']='OPENNMT'; "
            "from argostranslate import package; "
            "assert {('en','es'),('es','en')} <= "
            "{(p.from_code,p.to_code) for p in package.get_installed_packages()}")
    completed=subprocess.run([str(executable),"-c",script],cwd=str(root),stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    return completed.returncode==0


def prepare(root, executable, repair=False):
    root=Path(root).resolve()
    executable=Path(executable)
    marker=root/".venv"/".wme_ready"
    fingerprint=requirements_fingerprint(root)
    ensure_glossary(root)
    if not repair:
        try:
            if marker.read_text(encoding="ascii").strip()==fingerprint and dependencies_ready(root):
                return False
        except (OSError,ValueError):
            pass
    # Only a missing/incomplete or deliberately repaired installation reaches here.
    print("Preparando el traductor. Esto solo es necesario en la primera apertura.",flush=True)
    marker.unlink(missing_ok=True)
    if repair or not dependencies_ready(root):
        run_checked([str(executable),"-m","pip","install","-r",str(root/"requirements.txt")],root)
    run_checked([str(executable),"-m","pip","check"],root)
    if repair or not models_ready(root,executable):
        run_checked([str(executable),str(root/"setup_models.py")],root)
    tmp=marker.with_suffix(".tmp")
    tmp.write_text(fingerprint+"\n",encoding="ascii")
    tmp.replace(marker)
    return True


def launch(root,executable,repair=False):
    root=Path(root).resolve()
    executable=Path(executable)
    prepare(root,executable,repair)
    pythonw=executable.with_name("pythonw.exe")
    if not pythonw.is_file():
        raise LaunchError("No se encuentra pythonw.exe en el entorno virtual.")
    subprocess.Popen([str(pythonw),str(root/"app.py")],cwd=str(root),close_fds=True)


def main():
    parser=argparse.ArgumentParser(description="Abrir WME Discord Translator")
    parser.add_argument("--reparar",action="store_true",help="Revisar instalación y volver a comprobar los modelos.")
    args=parser.parse_args()
    try:
        launch(Path(__file__).parent,sys.executable,args.reparar)
    except (OSError,ValueError,subprocess.CalledProcessError,LaunchError) as exc:
        print("Error de instalación o inicio:",exc,file=sys.stderr,flush=True)
        return 1
    return 0


if __name__=="__main__":
    sys.exit(main())
