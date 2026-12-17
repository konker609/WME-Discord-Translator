"""Simulate release distribution and verify rollback without using GitHub."""
import hashlib
import io
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import zipfile

import updater


class UpdaterTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name)
        self.files={name:b'# sample\n' if name.endswith('.py') else b'sample\n' for name in updater.REQUIRED}
        self.files['version.py']=b"VERSION = '0.3.1'\n"
        self.files['requirements.txt']=b'dependency==1\n'
        for name,value in self.files.items(): (self.root/name).write_bytes(value)
        (self.root/'config.json').write_text('{"theme":"light"}')
        (self.root/'glosario.json').write_text('{"WME":"WME"}')
        (self.root/'.venv').mkdir()
        (self.root/'.venv'/'test').write_text('keep')
        self.original={name:(self.root/name).read_bytes() for name in self.files}

    def release(self, files=None, version='0.3.2',extra=None):
        data=dict(self.files if files is None else files)
        data['version.py']=f"VERSION = '{version}'\n".encode()
        data['app.py']=b'# new app\n'
        stream=io.BytesIO()
        with zipfile.ZipFile(stream,'w',zipfile.ZIP_DEFLATED) as z:
            for name,value in data.items(): z.writestr(updater.PREFIX+name,value)
            for name,value in (extra or {}).items(): z.writestr(name,value)
        blob=stream.getvalue()
        rel=updater.Release(version,hashlib.sha256(blob).hexdigest(),len(blob),'Novedades')
        return rel,blob

    def stage(self,release,blob):
        return updater.prepare_update(self.root,release,downloader=lambda url,limit:blob)

    def test_check_new_and_current(self):
        rel,blob=self.release()
        raw=json.dumps({'schema':1,**rel.__dict__}).encode()
        download=lambda url,limit: raw
        self.assertEqual(updater.check_update('0.3.1',download),rel)
        self.assertIsNone(updater.check_update('0.3.2',download))
        self.assertIsNone(updater.check_update('0.4.0',download))

    def test_install_preserves_user_files_and_backup(self):
        rel,blob=self.release(extra={updater.PREFIX+'new_module.py':b'# new module'})
        stage=self.stage(rel,blob)
        backup=updater.install_update(self.root,stage)
        self.assertEqual(updater.read_version((self.root/'version.py').read_text()),'0.3.2')
        self.assertEqual((self.root/'app.py').read_bytes(),b'# new app\n')
        self.assertEqual((backup/'app.py').read_bytes(),self.original['app.py'])
        self.assertEqual((self.root/'config.json').read_text(),'{"theme":"light"}')
        self.assertEqual((self.root/'glosario.json').read_text(),'{"WME":"WME"}')
        self.assertEqual((self.root/'.venv'/'test').read_text(),'keep')
        self.assertTrue((self.root/'new_module.py').exists())

    def test_corrupted_hash(self):
        rel,blob=self.release()
        with self.assertRaises(updater.UpdateError):
            self.stage(rel,blob[:-1]+bytes([blob[-1]^1]))

    def test_paths_and_user_files_rejected(self):
        for name in ('../escape.py','WME_Discord_Translator/../x.py',
                     'WME_Discord_Translator/config.json','WME_Discord_Translator/glosario.json',
                     'WME_Discord_Translator/.venv/evil.py','WME_Discord_Translator/CON.py',
                     'WME_Discord_Translator/APP.py'):
            with self.subTest(name=name):
                rel,blob=self.release(extra={name:b'evil'})
                with self.assertRaises(updater.UpdateError): self.stage(rel,blob)

    def test_changed_requirements_rejected(self):
        rel,blob=self.release(files={**self.files,'requirements.txt':b'new'})
        with self.assertRaises(updater.UpdateError): self.stage(rel,blob)

    def test_downgrade_rejected(self):
        for version in ('0.3.0','0.3.1'):
            rel,blob=self.release(version=version)
            with self.assertRaises(updater.UpdateError): self.stage(rel,blob)

    def test_rollback_after_replacement_error(self):
        rel,blob=self.release(extra={updater.PREFIX+'aaa_new.py':b'# new'})
        stage=self.stage(rel,blob)
        real_replace=os.replace
        failed=False
        def fail_once(src,dest):
            nonlocal failed
            if Path(dest)==self.root/'engine.py' and not failed:
                failed=True
                raise OSError('simulated file lock')
            return real_replace(src,dest)
        with patch('updater.os.replace',side_effect=fail_once):
            with self.assertRaises(updater.UpdateError): updater.install_update(self.root,stage)
        self.assertTrue(failed)
        for name,old in self.original.items(): self.assertEqual((self.root/name).read_bytes(),old)
        self.assertFalse((self.root/'aaa_new.py').exists())
        self.assertEqual((self.root/'config.json').read_text(),'{"theme":"light"}')

    def test_manifest_validation(self):
        rel,_=self.release()
        for bad in ({'schema':2}, {'schema':1,**rel.__dict__,'version':'../x'},
                    {'schema':1,**rel.__dict__,'sha256':'bad'},
                    {'schema':1,**rel.__dict__,'size':updater.LIMIT+1}):
            with self.subTest(bad=bad):
                with self.assertRaises(updater.UpdateError): updater.parse_manifest(json.dumps(bad).encode())

if __name__=='__main__': unittest.main()
