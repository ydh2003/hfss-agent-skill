# IronPython 2.7; appended to the generated, one-use AttachHFSS.py.
def _run_manual(spec, desktop):
    import hashlib
    import json
    from System import AppDomain
    from System.Diagnostics import Process
    pid = int(Process.GetCurrentProcess().Id)
    if pid != spec['target']['pid']:
        raise ValueError('Run this script in the selected HFSS GUI')
    domain = AppDomain.CurrentDomain
    key = 'HFSS.Controller.ManualSession'
    if domain.GetData(key) or os.environ.get('HFSS_BRIDGE_SESSION_DIR'):
        raise ValueError('This GUI already has a Relay')
    path = os.path.join(spec['folder'], 'relay', 'hfss_relay.py')
    with open(path, 'rb') as stream:
        if hashlib.sha256(stream.read()).hexdigest() != spec['digest']:
            raise ValueError('Relay digest mismatch')
    # Atomic single use: even a repeated menu click cannot restart this session.
    os.mkdir(os.path.join(spec['folder'], 'claimed'))
    domain.SetData(key, spec['session_id'])
    try:
        if desktop is None:
            import ScriptEnv
            ScriptEnv.Initialize('Ansoft.ElectronicsDesktop')
            desktop = oDesktop
        scope = dict(oDesktop=desktop, _manual_session=spec, run_legacy=run_legacy)
        execfile(path, scope, scope)
    finally:
        domain.SetData(key, None)
    # Signal only after the resident loop has returned. Never shut down the desktop.
    with open(os.path.join(spec['folder'], 'session.json')) as stream:
        session = json.load(stream)
    if session['state'] != 'DETACHED':
        raise RuntimeError('Relay failed; inspect status/relay_traceback.txt')
    result = os.path.join(spec['folder'], 'status', 'detached.json')
    identity = dict((k, session[k]) for k in ('aedt_pid', 'aedt_start_ticks', 'relay_instance_id'))
    with open(result + '.tmp', 'w') as stream:
        json.dump(dict(session_id=spec['session_id'], identity=identity), stream)
    os.rename(result + '.tmp', result)


_run_manual(globals().pop('_manual_session'), globals().get('oDesktop'))
