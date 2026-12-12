"""Launch, inspect or run one trusted task on a Linux ScriptEnv session."""
import argparse
from contextlib import contextmanager
import hashlib
import importlib
import json
import os
from pathlib import Path
import runpy
import socket
import sys
import uuid


def positive_int(value):
    number = int(value)
    if number < 1:
        raise argparse.ArgumentTypeError('expected a positive integer')
    return number


def port_number(value):
    port = positive_int(value)
    if port > 65535:
        raise argparse.ArgumentTypeError('invalid port')
    return port


def script_env():
    folder = Path(os.environ['HFSS_SCRIPTENV_DIR']).resolve(strict=True)
    sys.path.insert(0, str(folder))
    module = importlib.import_module('ScriptEnv')
    if Path(module.__file__).resolve().parent != folder:
        raise RuntimeError('ScriptEnv loaded from another installation')
    if not all(callable(getattr(module, name, None)) for name in ('Connect', 'Release')):
        raise RuntimeError('ScriptEnv requires Connect and Release')
    return module


def report(**fields):
    print('HFSS_SESSION=' + json.dumps(fields), flush=True)


def listening_sockets(proc_net, port):
    for name in ('tcp', 'tcp6'):
        table = proc_net / name
        if name == 'tcp6' and not table.exists():
            continue
        for line in table.read_text().splitlines()[1:]:
            fields = line.split()
            address, hex_port = fields[1].split(':')
            if fields[3] == '0A' and int(hex_port, 16) == port:
                yield address, fields[9]


def process_start_ticks(process):
    if process.stat().st_uid != os.geteuid():
        raise RuntimeError('the selected PID belongs to another user')
    return int((process / 'stat').read_text().rsplit(')', 1)[1].split()[19])


def verify_listener(process, port):
    sockets = set()
    for fd in (process / 'fd').iterdir():
        try:
            sockets.add(os.readlink(fd))
        except FileNotFoundError:
            continue
    local = {'0100007F', '00000000', '00000000000000000000000001000000',
             '00000000000000000000000000000000', '0000000000000000FFFF00000100007F'}
    for address, inode in listening_sockets(process / 'net', port):
        if address in local and 'socket:[{}]'.format(inode) in sockets:
            return
    raise RuntimeError('selected PID does not own the listener')


@contextmanager
def session_lock(pid, ticks):
    import fcntl
    root = Path.home() / '.hfss-agent-locks'
    root.mkdir(mode=0o700, exist_ok=True)
    if root.is_symlink() or root.stat().st_uid != os.geteuid() or root.stat().st_mode & 0o077:
        raise RuntimeError('expected a private lock directory')
    with (root / '{}-{}-{}'.format(socket.gethostname(), pid, ticks)).open('a') as handle:
        fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield


def target(desktop, args):
    project = desktop.GetActiveProject()
    design = project.GetActiveDesign() if project is not None else None
    name = str(project.GetName()) if project is not None else None
    view = str(design.GetName()) if design is not None else None
    path = None
    if project is not None and project.GetPath():
        path = str((Path(str(project.GetPath())) / (name + '.aedt')).resolve())
    if args.project is not None and name != args.project:
        raise RuntimeError('active project mismatch')
    if args.design is not None and view != args.design:
        raise RuntimeError('active design mismatch')
    if args.project_file and path != str(args.project_file.resolve(strict=True)):
        raise RuntimeError('active project file mismatch')
    return dict(project=name, project_file=path, design=view)


def run_script(script, desktop, arguments):
    previous = sys.argv
    sys.argv = [str(script)] + list(arguments)
    try:
        runpy.run_path(str(script), run_name='__main__', init_globals={
            'oDesktop': desktop, 'oAnsoftApplication': globals().get('oAnsoftApplication')})
    except SystemExit as exc:
        raise RuntimeError('task exited before returning: {!r}'.format(exc.code)) from exc
    finally:
        sys.argv = previous


def connect(module, args, task):
    process = Path('/proc') / str(args.pid)
    ticks = process_start_ticks(process)
    if args.start_ticks is not None and args.start_ticks != ticks:
        raise RuntimeError('session was restarted')
    verify_listener(process, args.port)
    style = os.environ.get('HFSS_CONNECT_STYLE', 'port')
    if style not in ('port', 'host-port'):
        raise ValueError('invalid HFSS_CONNECT_STYLE')
    module.Connect(*([args.port] if style == 'port' else ['127.0.0.1', args.port]))
    try:
        desktop = globals()['oDesktop']
        if int(desktop.GetProcessID()) != args.pid or process_start_ticks(process) != ticks:
            raise RuntimeError('ScriptEnv returned a different AEDT process')
        exe = Path(str(desktop.GetExeDir())).resolve(strict=True)
        if exe != Path(os.environ['HFSS_INSTALL']).resolve(strict=True):
            raise RuntimeError('installation mismatch')
        selected = target(desktop, args)
        task.update(selected, pid=args.pid, start_ticks=ticks, port=args.port,
                    hostname=socket.gethostname(), version=str(desktop.GetVersion()), exe_dir=str(exe))
        report(action='connect', **task)
        if args.script:
            if target(desktop, args) != selected:
                raise RuntimeError('active target changed')
            task['stage'] = 'script'
            run_script(args.script, desktop, args.arg)
            task['stage'] = 'release'
    finally:
        failed = sys.exc_info()[0] is not None
        try:
            module.Release()
        except (Exception, SystemExit) as exc:
            if not failed:
                raise RuntimeError('release failed') from exc
            task['release_error'] = str(exc)


def execute(module, args):
    if not args.script:
        return connect(module, args, {})
    task = dict(run_id=uuid.uuid4().hex, stage='preflight', state='failed')
    try:
        args.script = args.script.resolve(strict=True)
        if not args.script.is_file() or args.script.suffix != '.py':
            raise ValueError('expected a Python file')
        task['script_sha256'] = hashlib.sha256(args.script.read_bytes()).hexdigest()
        with session_lock(args.pid, args.start_ticks):
            task['stage'] = 'connect'
            connect(module, args, task)
        task.update(stage='done', state='script_completed')
    except (Exception, SystemExit, KeyboardInterrupt) as exc:
        task['error'] = str(exc)
        raise RuntimeError('task failed; inspect before retrying: {}'.format(exc)) from exc
    finally:
        print('HFSS_TASK=' + json.dumps(task), flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command')
    commands.add_parser('probe', aliases=['doctor'])
    launch = commands.add_parser('launch')
    launch.add_argument('--port', required=True, type=port_number)
    launch.add_argument('--non-graphical', action='store_true')
    attach = commands.add_parser('connect')
    attach.add_argument('--port', required=True, type=port_number)
    attach.add_argument('--pid', required=True, type=positive_int)
    attach.add_argument('--start-ticks', type=positive_int)
    attach.add_argument('--project')
    attach.add_argument('--project-file', type=Path)
    attach.add_argument('--design')
    attach.add_argument('--script', type=Path)
    attach.add_argument('--arg', action='append', default=[])
    attach.add_argument('--opens-project', action='store_true', help='trusted task opens and validates its own project')
    args = parser.parse_args()
    if not args.command:
        parser.error('choose a command')
    if args.command == 'launch':
        if any(listening_sockets(Path('/proc/net'), args.port)):
            raise RuntimeError('port already in use')
        path = os.environ['HFSS_LAUNCHER']
        os.execv(path, [path, '-grpcsrv', str(args.port)] + (['-ng'] if args.non_graphical else []))
    if args.command in ('probe', 'doctor'):
        report(action=args.command, script_env=script_env().__file__, python=sys.executable,
               launcher_executable=os.access(os.environ['HFSS_LAUNCHER'], os.X_OK), evidence='imported')
        return
    if args.script and (not args.start_ticks or not (args.opens_project or (args.project_file and args.design))):
        parser.error('--script requires --start-ticks and either --project-file + --design or --opens-project')
    if args.opens_project and (args.project_file or args.design or args.project or not args.script):
        parser.error('--opens-project is for a self-selecting script only')
    execute(script_env(), args)


if __name__ == '__main__':
    try:
        main()
    except Exception as exc:
        print('HFSS error: ' + str(exc), file=sys.stderr)
        sys.exit(1)
