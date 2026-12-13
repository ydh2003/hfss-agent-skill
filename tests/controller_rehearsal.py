"""Offline rehearsal against the combined ZIP, not a desktop or license test."""
import io
import json
import os
from pathlib import Path
import shutil
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

# Invoked only by the combined package test in a fresh interpreter and private cwd.
root = Path(sys.argv.pop(1)).resolve()
sys.path.insert(0, str(root / 'hfss/scripts'))
import controller_2021 as gui

gui.load_controller()
import batch
from hfss_controller import launcher, session
from hfss_controller.util import atomic_write_json, read_json


class Desktop:
    def __init__(self, install, path):
        self.install, self.path, self.open = install, path, False

    def GetProcessID(self): return 1234
    def GetVersion(self): return '2021.1.0'
    def GetExeDir(self): return str(self.install)
    def GetProjectList(self): return ['Tee'] if self.open else []
    def GetActiveProject(self): return self if self.open else None
    def GetPath(self): return str(self.path.parent)
    def GetName(self): return 'Tee'
    def GetMessages(self, *args): return []

    def OpenProject(self, path):
        if self.path != Path(path) or self.open:
            raise ValueError('unexpected open')
        self.open = True
        self.value = self.path.read_text().splitlines()[-1]

    def GetActiveDesign(self):
        return SimpleNamespace(GetName=lambda: 'TeeModel', GetDesignType=lambda: 'HFSS',
                               GetVariables=lambda: ['offset'], GetVariableValue=lambda key: self.value,
                               ChangeProperty=self.change)

    def change(self, props): self.value = props[1][2][1][-1]
    def Save(self): self.path.write_bytes(self.path.read_bytes().splitlines()[0] + b'\n' + self.value.encode())
    def CloseProject(self, name): self.open = False


class Rehearsal(unittest.TestCase):
    def fixture(self):
        tmp = Path.cwd() / self._testMethodName
        tmp.mkdir()
        work = tmp / 'work'
        project = tmp / 'copy/Tee.aedt'
        project.parent.mkdir(0o700)
        project.write_bytes(b"$begin 'Desktop' Version(2021, 1)\n0in")
        project.chmod(0o600)
        marker = project.parent / '.reviewed-copy'
        marker.touch(mode=0o600)
        original = tmp / 'Original.aedt'
        shutil.copyfile(project, original)
        install = tmp / 'install'
        install.mkdir()
        (install / 'ansysedt').touch()
        (install / 'ansysedt.exe').write_bytes(b'test')
        (install / 'product.info').write_text('AnsProductVersion="21.1"\n')
        desktop = Desktop(install, project)
        os.environ.update(HFSS_INSTALL=str(install), HFSS_LAUNCHER=str(install / 'ansysedt'),
                          DISPLAY=':test', XAUTHORITY=str(Path.cwd() / 'unused'))
        args = SimpleNamespace(project=project, source=original, design='TeeModel', variable='offset',
                               run_dir=work, command='launch', pin_2021=batch.digest(install / 'ansysedt.exe'))
        return args, desktop

    def test_manual(self):
        import builtins
        from hfss_controller import manual
        args, desktop = self.fixture()
        work = args.run_dir
        args.pid = os.getpid()
        args.command = 'prepare-attach'
        desktop.GetProcessID = lambda: args.pid
        desktop.open, desktop.value = True, '0.07in'  # not yet saved by the operator
        real_open = builtins.open
        def host_open(path, *a, **kw):
            if str(path) == '/proc/%d/stat' % args.pid:
                return io.StringIO('(ansysedt) ' + '0 ' * 19 + '9876')
            return real_open(path, *a, **kw)
        def execute(path, scope, local):
            exec(compile(Path(path).read_bytes(), str(path), 'exec'), scope, local)
        domain = {}
        proc = SimpleNamespace(Id=args.pid+1)
        current = SimpleNamespace(GetData=domain.get, SetData=domain.__setitem__)
        app = SimpleNamespace(OpenForms=[])
        ns = SimpleNamespace
        modules = {'StringIO':io, 'clr':ns(AddReference=lambda name: None),
                   'System':ns(AppDomain=ns(CurrentDomain=current)),
                   'System.Diagnostics':ns(Process=ns(GetCurrentProcess=lambda: proc)),
                   'System.Threading':ns(Thread=ns(CurrentThread=ns(ManagedThreadId=1))),
                   'System.Windows.Forms':ns(Application=app)}
        values = []
        def pump():
            if not values:
                ready = gui.manual_control(work, read_json(work/'invitation.json'), 'attach', 1)
                values.append(ready['initial_read']['after'])
            state = read_json(work/'binding.json')
            if (work/'pending.json').exists():
                task_id = read_json(work/'pending.json')['task_id']
                if not (work/'sessions'/state['session_id']/'tasks'/'completed'/task_id).exists():
                    return
                values.append(gui.collect(work, state, 1)['result']['after'])
            if len(values) < 4:
                act = 'change' if len(values)==2 else 'read'
                req = ns(action=act, key=str(len(values)), expect=values[-1],
                         value='0.1in' if act=='change' else None, saved_sha256=None)
                gui.submit(work,state,req)
                with self.assertRaisesRegex(ValueError,'collect pending'):
                    gui.manual_control(work,state,'detach',0)
            else:
                with self.assertRaisesRegex(ValueError,'user owns'):
                    gui.submit(work,state,ns(action='close',key='close'))
                with self.assertRaisesRegex(ValueError,'detach pending'):
                    gui.manual_control(work,state,'detach',0)
        app.DoEvents = pump
        with patch.dict(os.environ, HFSS_BRIDGE_SESSION_DIR='', HFSS_BRIDGE_POLL_INTERVAL_MS='50'), \
                patch.dict(sys.modules, modules), patch('builtins.open', host_open), \
                patch.dict(vars(builtins),execfile=execute,unicode=str,long=int), \
                patch.object(manual,'process_start_ticks',return_value=9876), \
                patch('hfss_controller.process_info.process_start_ticks',return_value=9876), \
                patch.object(launcher,'launch',side_effect=AssertionError('must not launch')):
            invite = gui.prepare(args)
            script = invite['run_script']
            scope = {'oDesktop':desktop}
            with self.assertRaisesRegex(ValueError, 'selected HFSS'):
                execute(script,scope,scope)
            proc.Id = args.pid
            execute(script,scope,scope)
            self.assertEqual(values,['0.07in','0.07in','0.1in','0.1in'])
            self.assertTrue(gui.manual_control(work,read_json(work/'binding.json'),'detach',1)['desktop_alive'])
            self.assertTrue(desktop.open)
            self.assertEqual(desktop.value,'0.1in')
            self.assertEqual(args.project.read_bytes(),args.source.read_bytes())
            self.assertFalse(domain['HFSS.Controller.ManualSession'])
            with self.assertRaises(OSError):
                execute(script,scope,scope)

    def test_same_desktop(self):
        args, desktop = self.fixture()
        work, original, project, install = args.run_dir, args.source, args.project, desktop.install
        peer = dict(oDesktop=desktop, unicode=str, long=int)

        def start(config):
            folder, _ = session.create_session(config)
            relay = folder / 'relay/hfss_relay.py'
            shutil.copyfile(launcher.relay_source_path(), relay)
            os.environ.update(HFSS_BRIDGE_SESSION_DIR=str(folder), HFSS_BRIDGE_INSTALL_ROOT=str(install))
            # Exercise exactly the pinned queue and task functions without bootstrapping AEDT.
            source, sep, _ = relay.read_text().partition('\nfor directory in (STATUS_DIR,')
            self.assertTrue(sep)
            with patch.dict(sys.modules, StringIO=io):
                exec(compile(source, str(relay), 'exec'), peer)
            peer.update(AEDT_START_TICKS=9876, RELAY_INSTANCE_ID='one',
                        execfile=lambda file, g, l: exec(compile(Path(file).read_bytes(), file, 'exec'), g, l))
            rec = session.update_session(folder, state='READY', interaction_mode='IDLE_INTERACTIVE',
                                         aedt_pid=1234, aedt_start_ticks=9876, relay_instance_id='one')
            peer['write_relay_status']('READY', 'IDLE_INTERACTIVE', 1234)
            peer['write_heartbeat']('IDLE', 'IDLE_INTERACTIVE')
            return dict(session=rec)

        with patch('hfss_controller.doctor.run_doctor', return_value={'status':'OK','processes':{'same_user_aedt':[]}}), \
                patch('hfss_controller.launcher.launch', side_effect=start), \
                patch('hfss_controller.process_info.process_start_ticks', return_value=9876):
            state = gui.prepare(args)
            folder = work / 'sessions' / state['session_id']
            def step(key, action, expect, value=None, saved=None):
                request = SimpleNamespace(key=key, action=action, expect=expect, value=value, saved_sha256=saved)
                gui.submit(work, state, request)
                if key == '01':
                    with self.assertRaisesRegex(ValueError, 'outcome unknown'):
                        gui.collect(work, state, 0)
                    with self.assertRaisesRegex(ValueError, 'collect first'):
                        gui.submit(work, state, request)
                peer['process_task'](read_json(work / 'pending.json')['task_id'], {})
                return gui.collect(work, state, 1)

            step('01', 'open', '0in')
            step('02', 'read', '0in')
            with self.assertRaisesRegex(ValueError, 'stale expected value rejected'):
                step('03', 'change', '0.2in', '0.1in')
            step('04', 'read', '0in')
            step('05', 'change', '0in', '0.1in')
            step('06', 'read', '0.1in')
            saved = step('07', 'save', '0.1in')['saved_sha256']
            self.assertNotEqual(saved, batch.digest(original))
            with self.assertRaisesRegex(ValueError, 'saved project digest'):
                step('bad', 'close', '0.1in', saved='0'*64)
            step('08', 'reopen', '0.1in', saved=saved)
            step('09', 'read', '0.1in')
            with self.assertRaises(FileExistsError):
                step('09', 'read', '0.1in')
            relay = folder / 'status/relay.json'
            rec = read_json(relay)
            for change in [dict(aedt_pid=1235), dict(aedt_start_ticks=9875), dict(relay_instance_id='other'),
                           dict(interactive_lease=dict(state='EXPIRED')), dict(state='STOPPED'),
                           dict(modal_health=dict(status='BLOCKING_MODAL'))]:
                atomic_write_json(relay, dict(rec, **change))
                with self.assertRaises(ValueError):
                    step('no', 'change', '0.1in', '0.3in')
            atomic_write_json(relay, rec)
            step('10', 'close', '0.1in', saved=saved)
            self.assertFalse(desktop.open)
            self.assertEqual(len(list(work.glob('step-*/result.json'))), 10)
            self.assertEqual(batch.digest(original), state['original_sha256'])
            self.assertEqual(batch.digest(project), saved)
            self.assertFalse((work / 'pending.json').exists())


if __name__ == '__main__':
    unittest.main(verbosity=2)
