"""First run, offline reuse and failure handling, without pip/network."""
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import launcher


class LauncherTests(unittest.TestCase):
    def setUp(self):
        d=tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.root=Path(d.name)
        (self.root/".venv").mkdir()
        (self.root/"requirements.txt").write_text("sample==1.0\n")
        (self.root/"glosario.predeterminado.json").write_text('{"default":true}')
        self.exe=self.root/".venv"/"python.exe"
        self.marker=self.root/".venv"/".wme_ready"

    def test_requirements_matching(self):
        (self.root/"requirements.txt").write_text("sample==1.0\nPillow>=10\n")
        with patch("launcher.version",side_effect={"sample":"1.0","Pillow":"10.2.0"}.__getitem__):
            self.assertTrue(launcher.dependencies_ready(self.root))
        with patch("launcher.version",side_effect={"sample":"1.1","Pillow":"10.2.0"}.__getitem__):
            self.assertFalse(launcher.dependencies_ready(self.root))

    def test_first_run_installs_and_prepares(self):
        with patch("launcher.dependencies_ready",return_value=False), patch("launcher.models_ready",return_value=False), patch("launcher.run_checked") as calls:
            self.assertTrue(launcher.prepare(self.root,self.exe))
        self.assertEqual(calls.call_count,3)
        self.assertIn("install",calls.call_args_list[0].args[0])
        self.assertEqual(self.marker.read_text().strip(),launcher.requirements_fingerprint(self.root))
        self.assertEqual((self.root/"glosario.json").read_text(),'{"default":true}')

    def test_existing_ready_models_no_pip_install(self):
        with patch("launcher.dependencies_ready",return_value=True), patch("launcher.models_ready",return_value=True), patch("launcher.run_checked") as calls:
            self.assertTrue(launcher.prepare(self.root,self.exe))
        self.assertEqual(calls.call_count,1)
        self.assertEqual(calls.call_args.args[0][-2:],["pip","check"])

    def test_later_open_no_network_commands_or_model_check(self):
        self.marker.write_text(launcher.requirements_fingerprint(self.root))
        (self.root/"glosario.json").write_text('{"custom":true}')
        with patch("launcher.dependencies_ready",return_value=True), patch("launcher.models_ready") as model_check, patch("launcher.run_checked") as calls:
            self.assertFalse(launcher.prepare(self.root,self.exe))
        model_check.assert_not_called(); calls.assert_not_called()
        self.assertEqual((self.root/"glosario.json").read_text(),'{"custom":true}')

    def test_failure_does_not_mark_installation_ready(self):
        with patch("launcher.dependencies_ready",return_value=False), patch("launcher.run_checked",side_effect=subprocess.CalledProcessError(1,"pip")):
            with self.assertRaises(subprocess.CalledProcessError):
                launcher.prepare(self.root,self.exe)
        self.assertFalse(self.marker.exists())

    def test_repair_uses_existing_environment(self):
        self.marker.write_text(launcher.requirements_fingerprint(self.root))
        with patch("launcher.run_checked") as calls, patch("launcher.models_ready") as models:
            self.assertTrue(launcher.prepare(self.root,self.exe,repair=True))
        self.assertEqual(calls.call_count,3)
        models.assert_not_called()

    def test_launch_opens_application(self):
        pythonw=self.exe.with_name("pythonw.exe")
        pythonw.touch()
        with patch("launcher.prepare") as prepare, patch("launcher.subprocess.Popen") as popen:
            launcher.launch(self.root,self.exe)
        prepare.assert_called_once()
        self.assertEqual(popen.call_args.args[0],[str(pythonw),str(self.root/"app.py")])


if __name__=="__main__": unittest.main()
