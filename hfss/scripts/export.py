# -*- coding: utf-8 -*-
"""Native BatchExtract task for one driven solution. Invoked by batch.py."""
import os
import json
import ScriptEnv

ScriptEnv.Initialize('Ansoft.ElectronicsDesktop')
project = oDesktop.GetActiveProject()
path = os.path.realpath(os.path.join(project.GetPath(), project.GetName() + '.aedt'))
if path != os.environ['HFSS_BATCH_PROJECT']:
    raise ValueError('project mismatch')
root = os.path.dirname(path)
with open(os.path.join(root, 'request.json')) as stream:
    req = json.load(stream)
design = project.SetActiveDesign(req['design'])
if design.GetName() != req['design'] or design.GetDesignType() != 'HFSS':
    raise ValueError('design mismatch')
analysis = design.GetModule('AnalysisSetup')
setup = req['setup']
if setup not in analysis.GetSetups() or req['sweep'] not in analysis.GetSweeps(setup):
    raise ValueError('unknown setup or sweep')
output = os.path.join(root, req['output'])
if os.path.exists(output):
    raise ValueError('old output')
solutions = design.GetModule('Solutions')
solutions.ExportNetworkData(req['variation'], [setup + ':' + req['sweep']], 3, output, ['All'],
                            True, req['ohm'], 'S', -1, 0, 15, True, True, False)
if not os.path.isfile(output) or not os.path.getsize(output):
    raise ValueError('no network data')
with open(os.path.join(root, 'export.json'), 'w') as stream:
    stream.write(json.dumps({'run_id': os.environ['HFSS_BATCH_ID'], 'project': path, 'design': design.GetName(),
                             'setup': setup, 'sweep': req['sweep'], 'variation': req['variation']}))
