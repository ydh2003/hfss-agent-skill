"""Guarded native batch calls on isolated copies of standalone AEDT projects."""
import argparse
import hashlib
import json
import math
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import uuid
from touchstone import verify

HERE = Path(__file__).resolve().parent
ERROR = re.compile(r'\[(?:error|fatal)\]|\b(?:fatal error|script macro error|license error|unexpected command line argument)\b', re.I)


def digest(path):
    sha = hashlib.sha256()
    with path.open('rb') as f:
        for block in iter(lambda: f.read(1048576), b''):
            sha.update(block)
    return sha.hexdigest()


def tree_digest(root):
    """Bind the entire sibling results tree, not just the project name."""
    h = hashlib.sha256()
    if root.is_symlink() or not root.is_dir():
        raise ValueError('expected real results directory')
    for path in sorted(root.rglob('*')):
        if path.is_symlink() or not (path.is_dir() or path.is_file()):
            raise ValueError('unexpected result file type')
        if path.is_file():
            h.update(path.relative_to(root).as_posix().encode('utf-8') + b'\0')
            h.update(digest(path).encode('ascii'))
    return h.hexdigest()


def solve_evidence(run, rec):
    # This parser deliberately recognizes only a scoped, single interpolating sweep.
    key = 'Project:{}, {} : [PROFILE]'.format(Path(rec['project']).stem, rec['setup'])
    adaptive = sweep = 0
    last = None
    with (run / 'aedt.log').open(encoding='utf-8-sig', errors='replace') as lines:
        for raw in lines:
            if key in raw:
                text = raw.split(key, 1)[1].strip()
                adaptive += int(text.startswith('Adaptive Passes converged ('))
                sweep += int(text.startswith('Interpolating sweep converged ('))
            prefix = key.replace('[PROFILE]', '[CONVERGE]')
            if prefix in raw:
                match = re.search(r'Pass Number:\s*(\d+);.*Max Mag\. Delta S:\s*([0-9.eE+-]+);', raw)
                if match:
                    last = {'pass': int(match[1]), 'max_delta_s': float(match[2])}
    return {'adaptive_messages': adaptive, 'interpolating_messages': sweep, 'last_adaptive': last}


def bind_solve(src, results, req):
    previous = json.loads((src.parent / 'status.json').read_text(encoding='utf-8'))
    if (previous.get('operation') != 'solve' or previous.get('state') != 'solve_completed'
            or previous.get('project') != str(src) or previous.get('design') != req['design']
            or previous.get('setup') != req['setup'] or not previous.get('run_id')
            or previous.get('solved_project_sha256') != digest(src)
            or previous.get('log_sha256') != digest(src.parent / 'aedt.log')
            or previous.get('results_sha256') != tree_digest(results)):
        raise ValueError('solve identity, scope or artifacts changed')
    return previous


def store(path, record):
    tmp = path.with_suffix('.tmp')
    tmp.write_text(json.dumps(record, indent=2, allow_nan=False) + '\n', encoding='utf-8')
    tmp.replace(path)


def invoke(run, record, argv, env, timeout):
    log = run / 'aedt.log'
    record.update(state='running', argv=argv)
    store(run / 'status.json', record)
    with (run / 'stdout').open('xb') as out, (run / 'stderr').open('xb') as err:
        rc = subprocess.run(argv, cwd=str(run), env=env, stdout=out, stderr=err, timeout=timeout).returncode
    record['process_exit'] = rc
    if rc:
        raise RuntimeError('AEDT exited with {}'.format(rc))
    if not log.is_file() or not log.stat().st_size:
        raise RuntimeError('missing AEDT log')
    normal = False
    for file in (log, run / 'stdout', run / 'stderr'):
        with file.open(encoding='utf-8-sig', errors='replace') as stream:
            for line in stream:
                if ERROR.search(line):
                    raise RuntimeError('AEDT reported an error; inspect {}'.format(file.name))
                if 'normal completion' in line.lower():
                    normal = True
    return normal


def receipt(run, name, record):
    data = json.loads((run / name).read_text(encoding='utf-8'))
    for key in ('run_id', 'project', 'design', 'setup', 'sweep', 'variation'):
        if key in record and record[key] != data.get(key):
            raise ValueError('receipt mismatch: '+key)
    return data


def require_name(name):
    if (not isinstance(name, str) or not name or name != name.strip() or name in ('.', '..')
            or name.startswith('-') or any(c in name for c in ':\r\n/\\*?;,')):
        raise ValueError('expected a single explicit design/setup name')
    return name


def check_2021(src, args):
    """Fail before opening an unqualified file, not just after a version mismatch."""
    root = Path(os.environ['HFSS_INSTALL']).resolve(strict=True)
    launcher = Path(os.environ['HFSS_LAUNCHER'])
    if (launcher != root / 'ansysedt' or launcher.resolve(strict=True).parent != root
            or (root / 'ansysedt.exe').is_symlink()
            or digest(root / 'ansysedt.exe') != args.pin_2021
            or 'AnsProductVersion="21.1"' not in (root / 'product.info').read_text().splitlines()):
        raise ValueError('unqualified AEDT 2021 installation or executable digest')
    with src.open('rb') as stream:
        header = stream.read(8192)
    if not re.search(rb"\$begin 'Desktop'\s+Version\(2021,\s*1\)", header):
        raise ValueError('not a recognizable native 2021 R1 standalone project')
    if args.command == 'solve':
        if getattr(args, 'auto_hpc', False) or args.cores != 1:
            raise ValueError('qualified legacy scope is one manual core only')
        if not getattr(args, 'inventory_status', None):
            raise ValueError('legacy solve requires --inventory-status')
        rec = json.loads(args.inventory_status.read_text(encoding='utf-8'))
        inv = rec['inventory']
        if (rec['state'] != 'inspected' or rec['operation'] != 'inspect' or rec['process_exit'] != 0
                or rec['source'] != str(src) or rec['input_sha256'] != digest(src)
                or inv['run_id'] != rec['run_id'] or inv['project'] != rec['project']
                or inv['aedt'] != '2021.1.0' or rec['argv'][0] != str(launcher)
                or rec.get('pin_2021') != args.pin_2021
                or inv['designs'] != [args.design] or inv['design'] != args.design
                or inv['setups'] != [args.setup] or len(inv['sweeps'][args.setup]) != 1):
            raise ValueError('unverified project, design or setup; require a reviewed single-scope copy')
        return rec


def batch(args):
    src = args.project.resolve(strict=True)
    if src.suffix.lower() != '.aedt' or not src.is_file():
        raise ValueError('expected a standalone .aedt')
    pin = getattr(args, 'pin_2021', None)
    if not pin:
        with src.open('rb') as stream:
            if re.search(rb"\$begin 'Desktop'\s+Version\(2021,\s*1\)", stream.read(8192)):
                raise ValueError('native 2021 R1 input requires a reviewed --pin-2021; never upgrade implicitly')
    if getattr(args, 'inventory_status', None) and not pin:
        raise ValueError('--inventory-status requires --pin-2021')
    qualified = check_2021(src, args) if pin else None
    run = args.run_dir.resolve()
    results = src.with_suffix('.aedtresults')
    if results in run.parents or run == results:
        raise ValueError('run directory must be outside source results')
    run.mkdir(mode=0o700)
    dst = run / src.name
    status = run / 'status.json'
    rec = dict(schema=1, run_id=uuid.uuid4().hex, operation=args.command, state='staging',
               source=str(src), project=str(dst), converged=None, artifact_verified=False)
    try:
        store(status, rec)
        rec['input_sha256'] = digest(src)
        if pin:
            rec['pin_2021'] = pin
            if qualified:
                rec['inventory_id'] = qualified['run_id']
                if qualified['input_sha256'] != rec['input_sha256']:
                    raise ValueError('source changed since preflight')
        shutil.copyfile(str(src), str(dst))
        if digest(dst) != rec['input_sha256']:
            raise ValueError('input changed during staging')
        if args.design:
            rec['design'] = require_name(args.design)
        env = dict(os.environ, HFSS_BATCH_ID=rec['run_id'], HFSS_BATCH_PROJECT=str(dst),
                   HFSS_BATCH_DESIGN=args.design or '')
        launcher = os.environ['HFSS_LAUNCHER']
        if not os.path.isabs(launcher):
            raise ValueError('use an absolute launcher path')
        cmd = [launcher, '-ng', '-LogFile', str(run / 'aedt.log')]
        if args.command == 'inspect':
            rec['with_results'] = bool(getattr(args, 'with_results', False))
            env['HFSS_BATCH_RESULTS'] = '1' if rec['with_results'] else '0'
            if rec['with_results']:
                if not args.design:
                    raise ValueError('--with-results requires --design')
                rec['results_sha256'] = tree_digest(results)
                copied = dst.with_suffix('.aedtresults')
                shutil.copytree(str(results), str(copied))
                if tree_digest(copied) != rec['results_sha256']:
                    raise ValueError('solution changed while staging')
            cmd += ['-BatchExtract', str(HERE / 'inventory.py')]
        elif args.command == 'solve':
            rec['setup'] = require_name(args.setup)
            rec['scope'] = args.design + ':Nominal:' + args.setup
            rec['auto_hpc'] = getattr(args, 'auto_hpc', False)
            cmd += ['-monitor', '-Local']
            if rec['auto_hpc']:
                cmd += ['-auto', '-machinelist', 'list=localhost:-1:{}:90%:0'.format(args.cores)]
            else:
                cmd += ['-machinelist', 'num=' + str(args.cores)]
            cmd += ['-BatchSolve', rec['scope']]
        else:
            if results.is_symlink() or not results.is_dir():
                raise ValueError('extract-existing requires sibling .aedtresults')
            if any(p.is_symlink() for p in results.rglob('*')):
                raise ValueError('stage real result files, not symlinks')
            plan = json.loads(args.spec.read_text(encoding='utf-8'))
            names, grid = plan['ports'], plan['freq_hz']
            z = float(plan['ohm'])
            if not isinstance(names, list) or not names or not isinstance(grid, list) or not grid or not math.isfinite(z) or z <= 0:
                raise ValueError('invalid expected network')
            rec.update(setup=require_name(plan['setup']), sweep=require_name(plan['sweep']),
                       variation=plan['variation'], ports=names, freq_hz=grid, ohm=z,
                       output='network.s{}p'.format(len(names)))
            copied = dst.with_suffix('.aedtresults')
            rec['results_sha256'] = tree_digest(results)
            linked = getattr(args, 'from_solve', False)
            if linked:
                previous = bind_solve(src, results, rec)
                if previous.get('pin_2021') != pin:
                    raise ValueError('different qualification for solve and export')
                rec.update(solve_id=previous['run_id'], results_sha256=previous['results_sha256'],
                           solve_log_sha256=previous['log_sha256'], solve_evidence=previous['evidence'])
            shutil.copytree(str(results), str(copied))
            if tree_digest(copied) != rec['results_sha256'] or digest(dst) != rec['input_sha256']:
                raise ValueError('solution changed while staging')
            store(run / 'request.json', rec)
            cmd += ['-BatchExtract', str(HERE / 'export.py')]
        normal = invoke(run, rec, cmd + [str(dst)], env, args.timeout)
        if pin:
            with (run / 'aedt.log').open(encoding='utf-8-sig', errors='replace') as stream:
                head = stream.read(4096)
            if ('ANSYS Electronics Desktop Version 2021.1.0,' not in head or
                    'Location: ' + str(Path(launcher).parent / 'ansysedt.exe') not in head):
                raise ValueError('unexpected live AEDT version or location')
        if 'results_sha256' in rec and tree_digest(results) != rec['results_sha256']:
            raise RuntimeError('source results changed')
        if digest(src) != rec['input_sha256']:
            raise RuntimeError('source project changed')
        if args.command == 'inspect':
            rec['inventory'] = receipt(run, 'inventory.json', rec)
            if pin and rec['inventory']['aedt'] != '2021.1.0':
                raise ValueError('unexpected inventory build')
            if rec['with_results'] and 'solved_variations' not in rec['inventory']:
                raise ValueError('missing result inventory')
            rec['state'] = 'inspected'
        elif args.command == 'solve':
            folder = dst.with_suffix('.aedtresults') / (args.design + '.results')
            if pin and any(p != folder for p in folder.parent.glob('*.results')):
                raise RuntimeError('unexpected non-target design results')
            if not normal or not folder.is_dir() or not any(p.is_file() and p.stat().st_size for p in folder.rglob('*')):
                raise RuntimeError('no normal completion or fresh design results')
            rec.update(state='solve_completed', solve_completed=True, evidence=solve_evidence(run, rec),
                       log_sha256=digest(run / 'aedt.log'), solved_project_sha256=digest(dst),
                       results_sha256=tree_digest(dst.with_suffix('.aedtresults')))
        else:
            receipt(run, 'export.json', rec)
            path = run / rec['output']
            if path.is_symlink():
                raise ValueError('unexpected output link')
            before = digest(path)
            verify(path, names, z, grid)
            if digest(path) != before:
                raise ValueError('export changed')
            rec.update(state='verified_existing_export', artifact_verified=True, sha256=before)
        store(status, rec)
    except (Exception, KeyboardInterrupt) as exc:
        unknown = isinstance(exc, (KeyboardInterrupt, subprocess.TimeoutExpired))
        rec.update(state='interrupted_unknown' if unknown else 'failed', error=str(exc))
        store(status, rec)
        raise
    return rec


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command')
    status = sub.add_parser('status', aliases=['collect'])
    status.add_argument('run_dir', type=Path)
    for name in ('inspect','solve','extract-existing'):
        p = sub.add_parser(name)
        p.add_argument('--project', type=Path, required=True)
        p.add_argument('--pin-2021', metavar='EXE_SHA256', help='require the reviewed native 2021 R1 installation and project')
        p.add_argument('--design', required=name!='inspect')
        p.add_argument('--run-dir', type=Path, required=True)
        p.add_argument('--timeout', type=float, help='optional deadline in seconds; reconcile before retry')
        if name == 'inspect':
            p.add_argument('--with-results', action='store_true', help='copy results and list driven solutions for --design')
        if name == 'solve':
            p.add_argument('--setup', required=True)
            p.add_argument('--inventory-status', type=Path, help='single-scope inspected status.json for --pin-2021')
            p.add_argument('--cores', type=int, default=1)
            p.add_argument('--auto-hpc', action='store_true', help='local auto scheduling with a core limit; AEDT 2026 R1')
        if name == 'extract-existing':
            p.add_argument('--spec', type=Path, required=True)
            p.add_argument('--from-solve', action='store_true', help='verify the adjacent solve receipt, log and results')
    args = parser.parse_args()
    if not args.command:
        parser.error('choose a command')
    if args.command in ('status','collect'):
        rec = json.loads((args.run_dir / 'status.json').read_text(encoding='utf-8'))
        if args.command == 'collect':
            if not rec.get('artifact_verified'):
                raise ValueError('no verified export')
            if digest(args.run_dir / rec['output']) != rec['sha256']:
                raise ValueError('artifact changed since verification')
    else:
        if getattr(args, 'cores', 1) <= 0 or (args.timeout is not None and not 0 < args.timeout < math.inf):
            parser.error('expected positive cores and timeout')
        rec = batch(args)
    print(json.dumps(rec, allow_nan=False))


if __name__ == '__main__':
    try:
        main()
    except (OSError, ValueError, KeyError, RuntimeError, subprocess.TimeoutExpired) as exc:
        sys.exit('HFSS batch: ' + str(exc))
