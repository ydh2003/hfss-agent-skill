"""Prepare a local Run Script handoff. No launch, window selection or process termination."""
import os
from pathlib import Path
import time

from .process_info import process_start_ticks
from .session import create_session
from .util import atomic_write_json, atomic_write_text, read_json, sha256_file


def invite(config, work, pid, target, source, original, payload, relay_digest):
    ticks = process_start_ticks(pid) if pid > 0 else None
    if not ticks or (os.name == 'posix' and (Path('/proc') / str(pid)).stat().st_uid != os.getuid()):
        raise ValueError('select a live AEDT process owned by this user')
    str(work).encode('ascii')
    folder, session = create_session(config)
    relay = folder / 'relay/hfss_relay.py'
    relay.write_bytes((Path(__file__).parent / 'resources/hfss_relay.py').read_bytes())
    if sha256_file(relay) != relay_digest:
        raise ValueError('Relay changed during preparation')
    sid = session['session_id']
    invitation = dict(mode='manual', session_id=sid, target=target, source=str(source),
                      original_sha256=original, saved_sha256=None, ticks=ticks)
    atomic_write_json(work / 'invitation.json', invitation)
    params = dict(session_id=sid, folder=str(folder), target=target, ticks=ticks,
                  detach=str(work / 'detach.json'), digest=relay_digest)
    # Embed the exact shared project checks. Only the user starts this file, inside AEDT.
    script = work / 'AttachHFSS.py'
    template = (Path(__file__).parent / 'resources/attach_2021.py').read_text(encoding='utf-8')
    atomic_write_text(script, payload.read_text(encoding='utf-8') + '\n_manual_session = ' +
                      ascii(params) + '\n' + template, 0o600)
    return dict(session_id=sid, run_script=str(script), pid=pid, desktop_started=False)


def detach(work, folder, state, timeout):
    request = dict(session_id=state['session_id'], identity=state['identity'])
    path = work / 'detach.json'
    if not path.exists():
        atomic_write_json(path, request)
    if read_json(path) != request:
        raise ValueError('detach request identity changed')
    receipt = folder / 'status/detached.json'
    deadline = time.monotonic() + timeout
    while not receipt.is_file():
        if time.monotonic() >= deadline:
            raise ValueError('detach pending; recheck detach, do not close the GUI')
        time.sleep(.1)
    if (read_json(receipt) != request or read_json(folder / 'session.json')['state'] != 'DETACHED'
            or process_start_ticks(state['target']['pid']) != state['identity']['aedt_start_ticks']):
        raise ValueError('unverified detach or desktop identity')
    return dict(session_id=state['session_id'], detached=True, desktop_alive=True)
