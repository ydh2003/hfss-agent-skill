"""Exercise both offline distributions, including the pinned Relay on a fake desktop."""
import ast
import hashlib
import json
import shutil
from unittest.mock import patch
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))
import build_skill
import controller_2021 as gui


class Distribution(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name).resolve()
        self.out = self.home / 'skill.zip'

    def unpack(self, with_controller=False):
        meta = build_skill.build(self.out, with_controller)
        with zipfile.ZipFile(self.out) as z:
            self.assertEqual(z.testzip(), None)
            self.assertEqual(len(z.namelist()), meta['entries'])
            self.assertTrue(all(p.startswith('hfss/') and '..' not in p for p in z.namelist()))
            dist = json.loads(z.read('hfss/distribution.json'))
            self.assertEqual(len(dist['sha256']), meta['entries'] - 1)
            for name, digest in dist['sha256'].items():
                self.assertEqual(hashlib.sha256(z.read('hfss/' + name)).hexdigest(), digest)
            z.extractall(self.home)
        return dist

    def run_cli(self, name, *args):
        return subprocess.run([sys.executable, '-I', '-B', '-S', str(self.home / 'hfss/scripts' / name), *args],
                              cwd=str(self.home), capture_output=True, text=True, timeout=15)

    def test_core_is_independent_and_reproducible(self):
        meta = self.unpack()
        self.assertEqual(meta['edition'], 'core')
        self.assertFalse((self.home / 'hfss/optional').exists())
        self.assertFalse(any('hfss_controller/' in f for f in meta['sha256']))
        second = self.home / 'second.zip'
        build_skill.build(second)
        self.assertEqual(second.read_bytes(), self.out.read_bytes())
        with self.assertRaises(FileExistsError):
            build_skill.build(second)
        # Normal batch usage, independent of the optional isolated runner.
        r = subprocess.run([sys.executable, '-B', 'hfss/scripts/batch.py', '--help'], cwd=str(self.home),
                           capture_output=True, text=True, timeout=15)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn('inspect', r.stdout)
        probe = self.run_cli('controller_2021.py', 'check')
        self.assertNotEqual(probe.returncode, 0)
        self.assertIn('optional Controller missing', probe.stderr)
        ast.parse((self.home / 'hfss/scripts/controller_2021.py').read_text(), feature_version=(3, 6))

    def test_component_and_license_gates(self):
        source = self.home / 'component'
        with patch.object(build_skill, 'COMPONENT', source):
            with self.assertRaisesRegex(ValueError, 'missing'):
                build_skill.build(self.out, with_controller=True)
            shutil.copytree(gui.COMPONENT, source)
            for name in ('NOTICE', 'LICENSE', gui.RELAY):
                with self.subTest(name=name):
                    (source / name).write_bytes(b'changed')
                    with self.assertRaisesRegex(ValueError, 'digest mismatch'):
                        build_skill.build(self.out, with_controller=True)
                    self.assertFalse(self.out.exists())
                    shutil.copyfile(gui.COMPONENT / name, source / name)
            (source / 'private.json').touch()
            with self.assertRaisesRegex(ValueError, 'unexpected file'):
                build_skill.build(self.out, with_controller=True)
            self.assertFalse(self.out.exists())
            # Even a missing or damaged component does not prevent a core-only build.
            core = self.unpack()
            self.assertEqual(core['core_license'], 'MIT')
            self.assertIsNone(core['controller_license'])
            self.assertIsNone(core['controller_notice'])

    def test_result_binds_request_and_readback(self):
        req = dict(action='read', pid=42, install='install', project='copy', design='design',
                   variable='x', expect='1mm')
        ids = dict(session_id='s', task_id='t', request_sha256='hash')
        pending = dict(ids, request=req)
        out = dict(req, version='2021.1.0', before='1mm', after='1mm')
        del out['expect']
        result = dict(ids, transport_status='COMPLETED', execution_status='RETURNED',
                      payloads={'script_result.json': out})
        self.assertEqual(gui.checked_result(result, pending), out)
        for k in (*ids, 'transport_status', 'execution_status'):
            with self.assertRaises(ValueError):
                gui.checked_result(dict(result, **{k:'wrong'}), pending)
        for k in out:
            with self.assertRaises(ValueError):
                gui.checked_result(dict(result, payloads={'script_result.json':dict(out, **{k:'wrong'})}), pending)

    def test_clean_bundle_and_protocol(self):
        source = gui.COMPONENT
        meta = self.unpack(with_controller=True)
        self.assertEqual(meta['edition'], 'with-controller')
        self.assertEqual(meta['controller_license_id'], 'PolyForm-Noncommercial-1.0.0')
        self.assertEqual(meta['sha256'][meta['controller_license']],
                         'ffcca38841adb694b6f380647e15f17c446a4d1656fed51a1e2041d064c94cc8')
        self.assertIn('Required Notice: Copyright (c) 2026 ydh2003',
                      (self.home / 'hfss' / meta['controller_notice']).read_text())
        self.assertEqual(meta['core_license'], 'MIT')
        self.assertEqual((self.home / 'hfss/LICENSE').read_text(), (ROOT / 'LICENSE').read_text())
        self.assertEqual({k[len('optional/hfss-controller/'):]: v for k, v in meta['sha256'].items()
                          if k.startswith('optional/')}, gui.LOCK['files'])
        second = self.home / 'again.zip'
        build_skill.build(second, with_controller=True)
        self.assertEqual(second.read_bytes(), self.out.read_bytes())
        self.assertEqual(meta['controller_revision'], gui.LOCK['revision'])
        self.assertEqual((self.home / 'hfss' / meta['controller_license']).read_bytes(), (source / 'LICENSE').read_bytes())
        probe = self.run_cli('controller_2021.py', 'check')
        self.assertEqual(probe.returncode, 0, probe.stderr)
        self.assertFalse(json.loads(probe.stdout)['desktop_started'])
        rehearsal = subprocess.run([sys.executable, '-I', '-B', '-S', str(ROOT / 'tests/controller_rehearsal.py'),
                                    str(self.home)], cwd=str(self.home), capture_output=True, text=True, timeout=30)
        self.assertEqual(rehearsal.returncode, 0, rehearsal.stderr)
        bundle = self.home / 'hfss/optional/hfss-controller'
        extra = bundle / 'src/unexpected.py'
        extra.write_text('raise AssertionError')
        self.assertIn('unexpected file', self.run_cli('controller_2021.py','check').stderr)
        extra.unlink()
        (bundle / gui.RELAY).write_bytes(b'changed')
        self.assertIn('digest mismatch', self.run_cli('controller_2021.py','check').stderr)


if __name__ == '__main__':
    unittest.main()
