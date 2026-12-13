# -*- coding: utf-8 -*-
"""In-process task for a selected Linux 2021.1.0 desktop. IronPython 2.7 compatible.

Call run_legacy(oDesktop, request) once per request. No attach or active-window fallback.
The caller stages a self-contained copy and checks the enclosing Relay receipt.
"""
import os
import re


def run_legacy(desktop, req):
    action = req['action']
    if action not in ('open', 'read', 'change', 'save', 'reopen', 'close'):
        raise ValueError('unknown action')
    pid = int(desktop.GetProcessID())
    version = str(desktop.GetVersion())
    exe = os.path.realpath(desktop.GetExeDir())
    if version != '2021.1.0' or pid != req['pid'] or exe != req['install']:
        raise ValueError('wrong desktop identity')
    path = req['project']
    if (not os.path.isabs(path) or path != os.path.realpath(path) or not path.endswith('.aedt')
            or os.path.dirname(path) != req['copy_dir'] or not os.path.isfile(path)
            or not os.path.isfile(os.path.join(req['copy_dir'], '.reviewed-copy'))):
        raise ValueError('expected a reviewed private project copy')
    name = os.path.basename(path)[:-5]
    variable = req['variable']
    if not variable or variable.startswith('$') or not req['design']:
        raise ValueError('expected a local variable and a design')

    def selected():
        p = desktop.GetActiveProject()
        if (not p or p.GetName() != name or list(desktop.GetProjectList()) != [name]
                or os.path.realpath(os.path.join(p.GetPath(), name + '.aedt')) != path):
            raise ValueError('wrong active copy')
        d = p.GetActiveDesign()
        if not d or d.GetName() != req['design'] or d.GetDesignType() != 'HFSS':
            raise ValueError('wrong active HFSS design')
        if variable not in list(d.GetVariables()):
            raise ValueError('missing design variable')
        return p, d, d.GetVariableValue(variable)

    def open_copy():
        if list(desktop.GetProjectList()):
            raise ValueError('opening requires an empty dedicated desktop')
        # Check the file format before AEDT can present an upgrade prompt.
        with open(path, 'rb') as stream:
            header = stream.read(8192)
        if not re.search(br"\$begin 'Desktop'\s+Version\(2021,\s*1\)", header):
            raise ValueError('not a native 2021 R1 copy')
        if os.path.islink(path[:-5] + '.aedtresults'):
            raise ValueError('linked result directory')
        desktop.OpenProject(path)
        return selected()

    project, design, before = open_copy() if action == 'open' else selected()
    # The one-time in-GUI handshake reads the current value, including unsaved edits.
    if not (action == 'read' and 'expect' not in req) and before != req['expect']:
        raise ValueError('stale expected value')
    target = before
    if action == 'change':
        target = req['value']
        if not target or target == before:
            raise ValueError('no change specified')
        design.ChangeProperty(['NAME:AllTabs', ['NAME:LocalVariableTab',
            ['NAME:PropServers', 'LocalVariables'], ['NAME:ChangedProps',
                ['NAME:' + variable, 'Value:=', target]]]])
    if action == 'save':
        project.Save()
    if action in ('reopen', 'close'):
        # Only submit after a separate successful save and an on-disk hash check.
        if req.get('saved') is not True:
            raise ValueError('confirm persistence before closing')
        desktop.CloseProject(name)
        if list(desktop.GetProjectList()):
            raise RuntimeError('project still open')
        if action == 'reopen':
            open_copy()
    after = selected()[2] if action != 'close' else None
    if action != 'close' and after != target:
        raise RuntimeError('readback mismatch; reconcile before retry')
    return dict(action=action, pid=pid, version=version, install=exe, project=path,
                design=req['design'], variable=variable, before=before, after=after)
