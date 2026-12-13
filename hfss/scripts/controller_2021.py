"""Opt-in client for a pinned, separately licensed Linux 2021 R1 GUI component.

Only the explicit launch command starts a desktop. This client never solves,
selects a window by focus, downloads a dependency, or retries a submission.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import sys
import time

HERE = Path(__file__).resolve().parent
COMPONENT = HERE.parent / 'optional' / 'hfss-controller'
LOCK = json.loads((HERE / 'controller_2021.lock.json').read_text(encoding='utf-8'))
RELAY = 'src/hfss_controller/resources/hfss_relay.py'
IDENTITY = ('aedt_pid', 'aedt_start_ticks', 'relay_instance_id')


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def component_files(root):
    """Read the pinned inventory only. Never import a build input or global package."""
    require(root.is_dir() and not root.is_symlink(),
            'optional Controller missing; use the full repository or --with-controller ZIP')
    files = {}
    for name, expected in LOCK['files'].items():
        path = root / name
        require(path.is_file() and path.resolve() == root.resolve() / name and not path.is_symlink(),
                'missing or linked component file: ' + name)
        body = path.read_bytes()
        require(hashlib.sha256(body).hexdigest() == expected, 'component digest mismatch: ' + name)
        files[name] = body
    require(root.resolve() == root, 'linked installation path')
    for p in root.rglob('*'):
        require(not p.is_symlink() and (p.is_dir() or p.relative_to(root).as_posix() in files),
                'unexpected file in Controller runtime: ' + str(p))
    return files


def load_controller():
    require(sys.flags.isolated and sys.flags.no_site and sys.dont_write_bytecode,
            'invoke with python3 -I -S -B to isolate the component')
    component_files(COMPONENT)
    sys.path[:0] = [str(COMPONENT / 'src'), str(HERE)]
    import hfss_controller as package
    from hfss_controller import launcher
    require(Path(package.__file__).resolve() == COMPONENT / 'src/hfss_controller/__init__.py'
            and launcher.relay_source_path() == COMPONENT / RELAY
            and package.__version__ == LOCK['version'] and package.PROTOCOL_VERSION == LOCK['protocol'],
            'unexpected Controller, Relay or protocol')
    return dict(controller=package.__version__, protocol=package.PROTOCOL_VERSION,
                license=LOCK['license'],
                source_revision=LOCK['revision'], relay_sha256=LOCK['files'][RELAY],
                component_verified=True, desktop_started=False)


def reviewed(path):
    marker = path.parent / '.reviewed-copy'
    require(path.is_absolute() and path.resolve(strict=True) == path and path.is_file()
            and path.suffix == '.aedt' and path.stat().st_nlink == 1
            and marker.is_file() and not marker.is_symlink()
            and not path.with_suffix('.aedtresults').is_symlink(), 'expected a reviewed independent copy')
    if os.name == 'posix':
        for item in (path.parent, path, marker):
            require(item.stat().st_uid == os.getuid() and not item.stat().st_mode & 0o077,
                    'project directory, copy and marker must be private')


def prepare(args):
    import batch
    from hfss_controller.config import load_config
    from hfss_controller.doctor import run_doctor
    from hfss_controller.launcher import launch
    from hfss_controller.util import atomic_write_json
    project, source, work = args.project, args.source, args.run_dir
    reviewed(project)
    require(source.is_absolute() and source.resolve(strict=True) == source and source.is_file()
            and source.parent != project.parent and not source.samefile(project), 'source must be separate')
    batch.check_2021(project, args)
    # The legacy IronPython request uses byte-string literals. Reject unsupported
    # text instead of sending escaped values to an older interpreter.
    for value in (str(project), args.design, args.variable, os.environ['HFSS_INSTALL']):
        value.encode('ascii')
    original = batch.digest(source)
    require(original == batch.digest(project), 'initial copy differs from original')
    require(args.design and args.variable and not args.variable.startswith('$'), 'expected local variable')
    manual = args.command == 'prepare-attach'
    if not manual:
        require(os.environ.get('DISPLAY') and os.environ.get('XAUTHORITY'), 'dedicated X11 display required')
    install = str(Path(os.environ['HFSS_INSTALL']).resolve(strict=True))
    cfg = dict(schema_version=1, installation=dict(root=install, launcher=os.environ['HFSS_LAUNCHER']),
               display=dict(display=os.environ.get('DISPLAY'), xauthority=os.environ.get('XAUTHORITY')),
               storage=dict(session_root=str(work / 'sessions')),
               safety=dict(require_no_unowned_same_user_aedt=True),
               relay=dict(ready_timeout_seconds=460, poll_interval_ms=250, ui_pump_interval_ms=20))
    require(work.is_absolute() and work.resolve() == work and project.parent not in work.parents,
            'use a new absolute run directory outside the copy')
    work.mkdir(mode=0o700)
    atomic_write_json(work / 'controller.json', cfg)
    config = load_config(work / 'controller.json')
    if manual:
        from hfss_controller.manual import invite
        return invite(config, work, args.pid, target_for(args, args.pid, install), source, original,
                      HERE / 'legacy_task.py', LOCK['files'][RELAY])
    health = run_doctor(config)
    atomic_write_json(work / 'doctor.json', health)
    require(health['status'] == 'OK' and not health['processes']['same_user_aedt'],
            'environment or existing desktop failed preflight; inspect doctor.json')
    if args.command == 'doctor':
        return health
    session = launch(config)['session']
    state = dict(session_id=session['session_id'], source=str(source), original_sha256=original,
                 identity={k: session[k] for k in IDENTITY}, saved_sha256=None,
                 mode='launch', target=target_for(args, session['aedt_pid'], install))
    atomic_write_json(work / 'binding.json', state)
    validate_session(work, state, idle=True)
    return state


def target_for(args, pid, install):
    return dict(project=str(args.project), copy_dir=str(args.project.parent), design=args.design,
                variable=args.variable, pid=pid, install=install)


def validate_session(work, state, idle=False):
    import batch
    from hfss_controller.process_info import process_start_ticks
    from hfss_controller.util import read_json
    sid, ident = state['session_id'], state['identity']
    require(re.fullmatch(r'session-[\w-]+', sid) and all(ident.get(k) for k in IDENTITY), 'bad identity')
    folder = work / 'sessions' / sid
    require(folder.resolve(strict=True) == folder, 'linked session')
    session = read_json(folder / 'session.json')
    relay = read_json(folder / 'status/relay.json')
    require(session['session_id'] == sid and session['session_dir'] == str(folder)
            and ident['aedt_pid'] == state['target']['pid']
            and process_start_ticks(ident['aedt_pid']) == ident['aedt_start_ticks']
            and batch.digest(folder / 'relay/hfss_relay.py') == LOCK['files'][RELAY],
            'session, process or Relay changed')
    for rec in (session, relay):
        require(all(rec[k] == ident[k] for k in IDENTITY) and rec['protocol_version'] == LOCK['protocol']
                and rec['relay_version'] == LOCK['version'], 'wrong PID, ticks, Relay or protocol')
        if idle:
            require(rec['state'] == 'READY' and rec['interaction_mode'] == 'IDLE_INTERACTIVE'
                    and (rec.get('interactive_lease') or {}).get('state') not in ('ACTIVE', 'EXPIRED'),
                    'not idle or held by operator')
    if idle:
        heartbeat = read_json(folder / 'status/heartbeat.json')
        require(heartbeat['state'] == 'IDLE' and not heartbeat.get('current_task_id'), 'Relay not idle')
        require(relay.get('modal_health', {}).get('status') != 'BLOCKING_MODAL'
                and 0 <= time.time() - (folder / 'status/heartbeat.json').stat().st_mtime <= 30,
                'blocked or stale Relay')
        require(not any(any((folder / 'tasks' / name).iterdir()) for name in ('incoming', 'pending', 'running')),
                'unresolved work in session')
    return folder


def checked_result(result, pending):
    req = pending['request']
    require(all(result[k] == pending[k] for k in ('session_id', 'task_id', 'request_sha256')),
            'result belongs to another request')
    require((result['transport_status'], result['execution_status']) == ('COMPLETED', 'RETURNED'),
            'script did not return successfully; inspect the private receipt')
    expected = {k: req[k] for k in ('action', 'pid', 'install', 'project', 'design', 'variable')}
    expected.update(version='2021.1.0', before=req['expect'],
                    after=None if req['action'] == 'close' else req.get('value', req['expect']))
    require(result['payloads']['script_result.json'] == expected, 'desktop readback mismatch')
    return expected


def submit(work, state, args):
    import batch
    from hfss_controller.transport import submit_task
    from hfss_controller.util import atomic_write_json
    require(not (work / 'pending.json').exists(), 'unresolved action: collect first; never resubmit')
    require(re.fullmatch('[a-zA-Z0-9_-]{1,64}', args.key), 'invalid operation key')
    if state.get('mode') == 'manual':
        require(args.action not in ('open', 'close', 'reopen'), 'user owns the project; use detach')
        require(not (work / 'detach.json').exists(), 'detach in progress or complete')
    req = dict(state['target'], action=args.action, expect=args.expect)
    for value in (args.expect, args.value):
        if value is not None:
            value.encode('ascii')
    project = Path(req['project'])
    reviewed(project)
    require(batch.digest(Path(state['source'])) == state['original_sha256'], 'original changed')
    require((args.action == 'change') == (args.value is not None), 'only change requires --value')
    if args.action == 'change':
        require(args.value and args.value != args.expect, 'no change requested')
        req['value'] = args.value
    if args.action in ('reopen', 'close'):
        require(state['saved_sha256'] and args.saved_sha256 == state['saved_sha256'] == batch.digest(project),
                'verify the saved project digest before closing')
        req['saved'] = True
    if args.action == 'open':
        require(batch.digest(project) == state['original_sha256'], 'initial copy changed')
    folder = validate_session(work, state, idle=True)
    job = work / ('step-' + args.key)
    job.mkdir(mode=0o700)  # Never reuse an operation key, even after an SSH interruption.
    script = job / 'request.py'
    script.write_bytes((HERE / 'legacy_task.py').read_bytes() +
                       ('\nresult = run_legacy(oDesktop, ' + ascii(req) + ')\n').encode('ascii'))
    pending = dict(key=args.key, session_id=state['session_id'], request=req, request_sha256=batch.digest(script))
    atomic_write_json(work / 'pending.json', pending)
    receipt = submit_task(folder, state['session_id'], 'script', request_source=script,
                          mode='isolated', idempotency_key=args.key)
    atomic_write_json(job / 'submitted.json', receipt)
    require(not receipt['reused'] and receipt['request_sha256'] == pending['request_sha256'],
            'unexpected duplicate or changed payload; reconcile manually')
    pending['task_id'] = receipt['task_id']
    atomic_write_json(work / 'pending.json', pending)


def collect(work, state, timeout):
    import batch
    from hfss_controller.result import expanded_result
    from hfss_controller.task import wait_for_task
    from hfss_controller.util import atomic_write_json, read_json
    pending = read_json(work / 'pending.json')
    require(re.fullmatch(r'task-[\w-]+', pending.get('task_id', ''))
            and re.fullmatch('[a-zA-Z0-9_-]{1,64}', pending['key'])
            and pending['session_id'] == state['session_id'],
            'incomplete submission: inspect the session queue by key without replay')
    folder = validate_session(work, state)
    tid = pending['task_id']
    status = wait_for_task(folder, tid, timeout=timeout)
    require(status['task_state'] in ('COMPLETED', 'FAILED'),
            'outcome unknown: inspect task ' + tid + '; use collect, not another submission')
    result = expanded_result(folder, tid, include_payload=True)
    job = work / ('step-' + pending['key'])
    atomic_write_json(job / 'result.json', result)
    require(batch.digest(job / 'request.py') == pending['request_sha256']
            and all(pending['request'][k] == v for k, v in state['target'].items()),
            'recorded request or target changed')
    validate_session(work, state)
    require(batch.digest(Path(state['source'])) == state['original_sha256'], 'original changed')
    # A stale value is the only recognized, pre-mutation rejection. Do not treat it as success.
    rejected = (pending['request']['action'] == 'change' and status['task_state'] == 'FAILED'
                and result['execution_status'] == 'SCRIPT_EXCEPTION' and result['transport_status'] == 'FAILED'
                and 'stale expected value' in result['payloads'].get('traceback.txt', '')
                and all(result[k] == pending[k] for k in ('session_id', 'task_id', 'request_sha256')))
    if rejected:
        (work / 'pending.json').rename(job / 'rejected.json')
        raise ValueError('stale expected value rejected; read again')
    require(status['task_state'] == 'COMPLETED', 'task failed; inspect result.json before recovery')
    data = checked_result(result, pending)
    if data['action'] == 'save':
        state['saved_sha256'] = batch.digest(Path(data['project']))
    elif data['action'] == 'change':
        state['saved_sha256'] = None
    elif data['action'] in ('close', 'reopen'):
        require(batch.digest(Path(data['project'])) == state['saved_sha256'], 'saved copy changed')
    atomic_write_json(work / 'binding.json', state)
    (work / 'pending.json').rename(job / 'completed.json')
    return dict(result=data, task_id=tid, session_id=state['session_id'], saved_sha256=state['saved_sha256'])


def manual_control(work, state, command, timeout):
    from hfss_controller.manual import detach
    from hfss_controller.util import atomic_write_json, read_json
    require(state.get('mode') == 'manual', 'expected a manually opened session')
    require(not (work / 'pending.json').exists(), 'collect pending task first')
    if command == 'detach':
        folder = validate_session(work, state, idle=not (work / 'detach.json').exists())
        return detach(work, folder, state, timeout)
    require(not (work / 'detach.json').exists(), 'session already detaching or detached')
    status = work / 'sessions' / state['session_id'] / 'status'
    deadline = time.monotonic() + timeout
    while not (status / 'heartbeat.json').is_file():
        if (status / 'relay_traceback.txt').exists():
            raise ValueError('Relay startup failed; inspect private traceback')
        require(time.monotonic() < deadline, 'waiting for Run Script; recheck attach, not the bootstrap')
        time.sleep(.2)
    if 'identity' not in state:
        ready = read_json(status / 'relay.json')
        require(ready['aedt_start_ticks'] == state['ticks'], 'GUI process was replaced')
        state['identity'] = {k: ready[k] for k in IDENTITY}
    folder = validate_session(work, state, idle=True)
    atomic_write_json(work / 'binding.json', state)
    return dict(session_id=state['session_id'], identity=state['identity'],
                initial_read=read_json(folder / 'status/initial.json'))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest='command')
    sub.add_parser('check', help='offline component and protocol check; no AEDT')
    for name in ('doctor', 'launch', 'prepare-attach', 'attach', 'detach', 'step', 'collect'):
        cmd = sub.add_parser(name)
        cmd.add_argument('--run-dir', type=Path, required=True)
        if name == 'prepare-attach':
            cmd.add_argument('--pid', required=True, type=int)
        if name in ('doctor', 'launch', 'prepare-attach'):
            for field in ('source', 'project', 'design', 'variable', 'pin-2021'):
                cmd.add_argument('--' + field, required=True, type=Path if field in ('source', 'project') else str)
        else:
            cmd.add_argument('--timeout', type=int, default=160)
        if name == 'step':
            cmd.add_argument('action', choices=('open', 'read', 'change', 'save', 'reopen', 'close'))
            cmd.add_argument('--key', required=True)
            cmd.add_argument('--expect', required=True)
            cmd.add_argument('--value')
            cmd.add_argument('--saved-sha256')
    args = p.parse_args()
    if not args.command:
        p.error('select an operation')
    info = load_controller()
    if args.command == 'check':
        return info
    require(sys.platform.startswith('linux'), 'live Controller operations require Linux')
    os.umask(0o077)
    if args.command in ('doctor', 'launch', 'prepare-attach'):
        return prepare(args)
    import fcntl
    from hfss_controller.util import read_json
    work = args.run_dir
    require(work.resolve(strict=True) == work and work.stat().st_uid == os.getuid()
            and not work.stat().st_mode & 0o077 and 0 < args.timeout <= 600, 'invalid run directory or timeout')
    with (work / 'client.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        binding = work / 'binding.json'
        if args.command == 'attach' and not binding.exists():
            binding = work / 'invitation.json'
        state = read_json(binding)
        if args.command in ('attach', 'detach'):
            return manual_control(work, state, args.command, args.timeout)
        if args.command == 'step':
            submit(work, state, args)
        return collect(work, state, args.timeout)


if __name__ == '__main__':
    try:
        print(json.dumps(main(), indent=2, sort_keys=True))
    except (OSError, ValueError, KeyError, RuntimeError, ImportError) as exc:
        sys.exit('HFSS optional GUI: ' + str(exc))
