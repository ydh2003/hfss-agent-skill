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
    if not name or name.startswith('-') or any(c in name for c in ':\r\n'):
        raise ValueError('expected a single explicit design/setup name')
    return name


def batch(args):
    src = args.project.resolve(strict=True)
    if src.suffix.lower() != '.aedt' or not src.is_file():
        raise ValueError('expected a standalone .aedt')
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
            cmd += ['-BatchExtract', str(HERE / 'inventory.py')]
        elif args.command == 'solve':
            rec['setup'] = require_name(args.setup)
            rec['scope'] = args.design + ':Nominal:' + args.setup
            cmd += ['-monitor', '-Local', '-machinelist', 'num=' + str(args.cores), '-BatchSolve', rec['scope']]
        else:
            if results.is_symlink() or not results.is_dir():
                raise ValueError('extract-existing requires sibling .aedtresults')
            if any(p.is_symlink() for p in results.rglob('*')):
                raise ValueError('stage real result files, not symlinks')
            shutil.copytree(str(results), str(dst.with_suffix('.aedtresults')))
            plan = json.loads(args.spec.read_text(encoding='utf-8'))
            names, grid = plan['ports'], plan['freq_hz']
            z = float(plan['ohm'])
            if not isinstance(names, list) or not names or not isinstance(grid, list) or not grid or not math.isfinite(z) or z <= 0:
                raise ValueError('invalid expected network')
            rec.update(setup=require_name(plan['setup']), sweep=require_name(plan['sweep']),
                       variation=plan['variation'], ports=names, freq_hz=grid, ohm=z,
                       output='network.s{}p'.format(len(names)))
            store(run / 'request.json', rec)
            cmd += ['-BatchExtract', str(HERE / 'export.py')]
        normal = invoke(run, rec, cmd + [str(dst)], env, args.timeout)
        if digest(src) != rec['input_sha256']:
            raise RuntimeError('source project changed')
        if args.command == 'inspect':
            rec['inventory'] = receipt(run, 'inventory.json', rec)
            rec['state'] = 'inspected'
        elif args.command == 'solve':
            folder = dst.with_suffix('.aedtresults') / (args.design + '.results')
            if not normal or not folder.is_dir() or not any(p.is_file() and p.stat().st_size for p in folder.rglob('*')):
                raise RuntimeError('no normal completion or fresh design results')
            rec.update(state='solve_completed', solve_completed=True)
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
        p.add_argument('--design', required=name!='inspect')
        p.add_argument('--run-dir', type=Path, required=True)
        p.add_argument('--timeout', type=float, help='optional deadline in seconds; reconcile before retry')
        if name == 'solve':
            p.add_argument('--setup', required=True)
            p.add_argument('--cores', type=int, default=1)
        if name == 'extract-existing':
            p.add_argument('--spec', type=Path, required=True)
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
