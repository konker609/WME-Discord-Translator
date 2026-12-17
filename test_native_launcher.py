"""Launcher assembly and safety tests; actual compilation is Windows-only."""
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from PIL import Image
from brand_icon import make_icon,write_ico
import native_launcher as nl


def fake_pe():
    b=bytearray(256)
    b[:2]=b"MZ"
    b[0x3c:0x40]=(64).to_bytes(4,"little")
    b[64:68]=b"PE\0\0"
    return bytes(b)


class NativeLauncherTests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root=Path(temp.name)/"carpeta con espacios"
        self.root.mkdir(); (self.root/".venv").mkdir()
        self.target=self.root/nl.EXE_NAME
        self.compiler=self.root/"csc.exe"
        self.commands=[]

    def compiler_run(self,args,**kwargs):
        self.commands.append(args)
        if args[0]==str(self.compiler):
            exe=Path(next(a[5:] for a in args if a.startswith("/out:")))
            icon=Path(next(a[len("/win32icon:"):] for a in args if a.startswith("/win32icon:")))
            self.assertTrue(icon.exists())
            self.assertIn("/target:winexe",args)
            self.assertIn("ProcessStartInfo",Path(args[-1]).read_text(encoding="utf-8-sig"))
            exe.write_bytes(fake_pe())
        else:
            self.assertEqual(args[1],"--probe")
            self.assertTrue(nl.is_pe(args[0]))
        return SimpleNamespace(returncode=0,stdout=b"",stderr=b"")

    def test_build_probe_and_reuse(self):
        path=nl.create_launcher(self.root,compiler=self.compiler,runner=self.compiler_run)
        self.assertEqual(path,self.target)
        self.assertTrue(nl.existing_launcher(self.root))
        self.assertEqual(len(self.commands),2)
        nl.create_launcher(self.root,compiler=self.compiler,runner=self.compiler_run)
        self.assertEqual(len(self.commands),2)

    def test_existing_unrecognized_file_not_overwritten(self):
        self.target.write_bytes(b"personal")
        with self.assertRaises(nl.LauncherBuildError):
            nl.create_launcher(self.root,compiler=self.compiler,runner=self.compiler_run)
        self.assertEqual(self.target.read_bytes(),b"personal")
        self.assertFalse(self.commands)

    def test_failed_probe_does_not_publish(self):
        def run(args,**kwargs):
            result=self.compiler_run(args,**kwargs)
            if args[0]!=str(self.compiler): result.returncode=1
            return result
        with self.assertRaises(nl.LauncherBuildError):
            nl.create_launcher(self.root,compiler=self.compiler,runner=run)
        self.assertFalse(self.target.exists())
        self.assertFalse((self.root/".venv"/nl.MARKER_NAME).exists())

    def test_missing_compiler_is_clear(self):
        with self.assertRaises(nl.LauncherBuildError):
            nl.get_compiler(self.root)
        compiler=self.root/"Microsoft.NET"/"Framework64"/"v4.0.30319"/"csc.exe"
        compiler.parent.mkdir(parents=True)
        compiler.touch()
        self.assertEqual(nl.get_compiler(self.root),compiler)

    def test_multiresolution_icon(self):
        path=self.root/"icon.ico"
        write_ico(path)
        with Image.open(path) as ico:
            self.assertEqual(ico.ico.sizes(),{(16,16),(24,24),(32,32),(48,48),(64,64),(128,128),(256,256)})
        icon=make_icon(64)
        self.assertEqual(icon.size,(64,64))
        self.assertEqual(icon.getpixel((0,0))[3],0)
        self.assertGreater(icon.getpixel((32,32))[3],200)


if __name__=="__main__": unittest.main()
