import contextlib
import io
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from types import SimpleNamespace as Obj
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'hfss' / 'scripts'))
import batch
import session
import touchstone
import variables


class Workflows(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.project = self.root / 'Tee.aedt'
        self.project.write_text('fixture')
        self.run = self.root / 'work'
        self.args = Obj(command='inspect', project=self.project, run_dir=self.run, design='tee', timeout=None)
        env = patch.dict(os.environ, HFSS_LAUNCHER=str(self.root / 'launcher'), HFSS_INSTALL=str(self.root), HFSS_CONNECT_STYLE='port')
        env.start()
        self.addCleanup(env.stop)

    def test_guard_and_isolated_argv(self):
        script = self.root / 'task.py'
        script.write_text("import sys\nif __name__ == '__main__': oDesktop.ran(sys.argv[1:])\n")
        desktop = Mock()
        before = sys.argv
        session.run_script(script, desktop, ['x'])
        desktop.ran.assert_called_once_with(['x'])
        self.assertIs(before, sys.argv)

    def test_exit_is_failure_and_release_is_attempted(self):
        script = self.root / 'task.py'
        obj = Mock()
        obj.GetProcessID.return_value = 123
        obj.GetActiveProject.return_value = None
        obj.GetExeDir.return_value = str(self.root)
        module = Mock()
        args = Obj(pid=123, start_ticks=456, port=7000, project=None, design=None, project_file=None, script=script, arg=[])
        for code in ('None','0','1'):
            script.write_text('raise SystemExit('+code+')')
            out = io.StringIO()
            with patch.object(session, 'oDesktop', obj, create=True), patch.object(session,'session_lock',return_value=contextlib.nullcontext()), patch.object(session,'verify_listener'), patch.object(session,'process_start_ticks',return_value=456), contextlib.redirect_stdout(out):
                with self.assertRaisesRegex(RuntimeError, 'exited before'):
                    session.execute(module,args)
            self.assertIn('"state": "failed"',out.getvalue())
            self.assertNotIn('script_completed', out.getvalue())
        self.assertEqual(module.Release.call_count, 3)

    def test_same_name_wrong_copy(self):
        desktop = Mock()
        project = desktop.GetActiveProject.return_value
        project.GetName.return_value = 'Tee'
        project.GetPath.return_value = str(self.run)
        project.GetActiveDesign.return_value = None
        with self.assertRaisesRegex(RuntimeError,'file mismatch'):
            session.target(desktop, Obj(project='Tee',design=None,project_file=self.project))

    def test_missing_or_error_receipt(self):
        for i, msg in enumerate(['[error] No solution','ok']):
            self.args.run_dir = self.root / str(i)
            def fake(*a,**kw):
                (self.args.run_dir / 'aedt.log').write_text(msg)
                return Obj(returncode=0)
            with patch.object(batch.subprocess,'run',side_effect=fake):
                with self.assertRaises((RuntimeError, FileNotFoundError)):
                    batch.batch(self.args)
            self.assertEqual(json.loads((self.args.run_dir/'status.json').read_text())['state'],'failed')

    def test_scoped_solve(self):
        self.args.command='solve'
        self.args.setup='S1'
        self.args.cores=1
        def solve(argv,**kw):
            self.assertEqual(argv[-2], 'tee:Nominal:S1')
            (self.run/'aedt.log').write_text('Normal Completion')
            folder=self.run/'Tee.aedtresults'/'tee.results'
            folder.mkdir(parents=True)
            (folder/'data').write_text('test')
            return Obj(returncode=0)
        with patch.object(batch.subprocess,'run',side_effect=solve):
            report = batch.batch(self.args)
            self.assertIsNone(report['converged'])
            self.assertTrue(report['solve_completed'])
            with self.assertRaises(FileExistsError):
                batch.batch(self.args)

    def test_stale_inventory(self):
        (self.root/'inventory.json').write_text('{"run_id":"old"}')
        with self.assertRaises(ValueError):
            batch.receipt(self.root,'inventory.json',{'run_id':'new'})

    def test_touchstone_order_and_rejection(self):
        path = self.root/'network.s2p'
        path.write_text('! Port[1] = A\n! Port[2] = B\n# GHz S RI R 50\n1 0 0 2 0\n3 0 0 0\n')
        self.assertEqual(touchstone.verify(path,['A','B'],50,[1e9])['s'][0],[0,3,2,0])
        for names,z,f in [(['B','A'],50,1e9),(['A','B'],75,1e9),(['A','B'],50,2e9)]:
            with self.assertRaises(ValueError):
                touchstone.verify(path,names,z,[f])
        for bad in ['1 nan 0','1 0','1 0 0 1 0 0']:
            path=self.root/'network.s1p'
            path.write_text('# GHz S RI R 50\n'+bad)
            with self.assertRaises(ValueError):
                touchstone.read(path)

    def test_no_partial_edit(self):
        design=Mock()
        design.GetVariables.return_value=['a','b']
        design.GetVariableValue.return_value='1mm'
        with self.assertRaises(ValueError):
            variables.change(design,[dict(name='a', expect='1mm', value='2mm'),dict(name='b',expect='0mm',value='3mm')])
        design.ChangeProperty.assert_not_called()
