"""Inspect or apply a guarded group of HFSS design-variable edits in a selected session."""
import argparse
import json
from pathlib import Path


def change(design, edits):
    if not isinstance(edits, list) or not edits:
        raise ValueError('expected a nonempty edit list')
    names = set(design.GetVariables())
    changed = ['NAME:ChangedProps']
    targets = {}
    for item in edits:
        name, old, value = (item[k] for k in ('name','expect','value'))
        if name not in names or name.startswith('$') or name in targets or not isinstance(value, str) or not value:
            raise ValueError('invalid or duplicate local variable')
        if design.GetVariableValue(name) != old:
            raise ValueError('stale value: ' + name)
        changed.append(['NAME:' + name, 'Value:=', value])
        targets[name] = value
    design.ChangeProperty(['NAME:AllTabs', ['NAME:LocalVariableTab', ['NAME:PropServers','LocalVariables'], changed]])
    for name, value in targets.items():
        if design.GetVariableValue(name) != value:
            raise RuntimeError('unsaved edits: inspect ' + name)
    return targets


def main(desktop):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--edits', type=Path)
    parser.add_argument('--save', action='store_true')
    args = parser.parse_args()
    project = desktop.GetActiveProject()
    design = project.GetActiveDesign()
    if not args.edits:
        print(json.dumps({n: design.GetVariableValue(n) for n in design.GetVariables()}))
        return
    values = change(design, json.loads(args.edits.read_text(encoding='utf-8')))
    if args.save:
        project.Save()
    print(json.dumps({'readback': values, 'save_requested': args.save}))


if __name__ == '__main__':
    main(oDesktop)
