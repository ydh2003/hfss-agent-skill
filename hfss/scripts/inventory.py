# -*- coding: utf-8 -*-
"""Native BatchExtract script. Run only against a staged project, via batch.py."""
import json
import os
import ScriptEnv

ScriptEnv.Initialize('Ansoft.ElectronicsDesktop')
project = oDesktop.GetActiveProject()
expected = os.path.realpath(os.environ['HFSS_BATCH_PROJECT'])
actual = os.path.realpath(os.path.join(project.GetPath(), project.GetName() + '.aedt'))
if actual != expected:
    raise ValueError('Unexpected project path')
report = {'project': actual, 'aedt': oDesktop.GetVersion(), 'designs': list(project.GetTopDesignList()),
          'run_id': os.environ['HFSS_BATCH_ID']}
name = os.environ.get('HFSS_BATCH_DESIGN')
if name:
    design = project.SetActiveDesign(name)
    if design.GetName() != name or design.GetDesignType() != 'HFSS':
        raise ValueError('Expected the selected HFSS design')
    analysis = design.GetModule('AnalysisSetup')
    setups = list(analysis.GetSetups())
    raw = list(design.GetModule('BoundarySetup').GetExcitations())
    if len(raw) % 2:
        raise ValueError('Unexpected excitation data')
    report.update(design=name, solution_type=design.GetSolutionType(), setups=setups,
                  sweeps=dict((s, list(analysis.GetSweeps(s))) for s in setups),
                  excitations=[{'name': n, 'type': k} for n, k in zip(raw[::2], raw[1::2])])
    if os.environ.get('HFSS_BATCH_RESULTS') == '1':
        solved = {}
        solutions = design.GetModule('Solutions')
        for setup in setups:
            for sweep in ['LastAdaptive'] + report['sweeps'][setup]:
                key = setup + ' : ' + sweep
                result = solutions.ListVariations(key)
                if result is None:
                    raise ValueError('No variation response for ' + key)
                solved[key] = list(result)
        report['solved_variations'] = solved
path = os.path.join(os.path.dirname(expected), 'inventory.json')
if os.path.exists(path) or os.path.exists(path + '.part'):
    raise ValueError('Expected fresh inventory output')
with open(path + '.part', 'w') as stream:
    stream.write(json.dumps(report, sort_keys=True, indent=2, ensure_ascii=True))
os.rename(path + '.part', path)
