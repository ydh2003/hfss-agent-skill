"""Core-only tests are unconditional; opt in to real component packaging with HFSS_TEST_CONTROLLER."""
import ast
import hashlib
import json
import os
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

    def unpack(self, controller=None):
        meta = build_skill.build(self.out, controller, controller is not None)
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

    def test_authorization_and_source_gates(self):
        for source, opt_in in [(ROOT, False), (None, True), (self.home, True)]:
            with self.assertRaises(ValueError):
                build_skill.build(self.out, source, opt_in)
            self.assertFalse(self.out.exists())
        with self.assertRaisesRegex(ValueError, 'outside'):
            build_skill.build(ROOT / 'unsafe.zip', self.home, True)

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

    @unittest.skipUnless(os.environ.get('HFSS_TEST_CONTROLLER'), 'requires an authorized Controller checkout')
    def test_authorized_clean_bundle_and_protocol(self):
        source = Path(os.environ['HFSS_TEST_CONTROLLER']).resolve()
        meta = self.unpack(source)
        self.assertEqual(meta['edition'], 'authorized-internal')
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
