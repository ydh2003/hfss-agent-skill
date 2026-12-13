"""Build reproducible, offline Skill ZIPs from explicit, reviewed inputs only."""
import argparse
import hashlib
import io
import json
from pathlib import Path
import sys
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'hfss/scripts'))
from controller_2021 import LOCK, component_files

# Deliberately not a directory walk: private profiles, sessions and an installed
# optional runtime must never be pulled into the core archive by accident.
CORE = '''SKILL.md agents/openai.yaml assets/aedt-profile.example.sh assets/ssh_config.example
references/batch.md references/grpc.md references/legacy-2021.md references/controller-2021.md
references/profiles.md references/results.md scripts/aedt.sh scripts/batch.py scripts/export.py
scripts/inventory.py scripts/legacy_task.py scripts/session.py scripts/touchstone.py scripts/variables.py
scripts/controller_2021.py scripts/controller_2021.lock.json'''.split()


def build(output, controller=None, internal=False):
    if internal != (controller is not None):
        raise ValueError('provide both --controller-source and --authorized-internal-use, or neither')
    if internal and ROOT in output.resolve().parents:
        raise ValueError('keep the restricted bundle outside this repository')
    files = {}
    for name in ['LICENSE'] + ['hfss/' + n for n in CORE]:
        path = ROOT / name
        if path.resolve(strict=True) != path:
            raise ValueError('linked package input: ' + name)
        files['hfss/LICENSE' if name == 'LICENSE' else name] = path.read_bytes().replace(b'\r\n', b'\n')
    if internal:
        for name, body in component_files(controller, installed=False).items():
            files['hfss/optional/hfss-controller/' + name] = body
    meta = dict(edition='authorized-internal' if internal else 'core',
                controller_revision=LOCK['revision'] if internal else None,
                controller_license='optional/hfss-controller/LICENSE' if internal else None,
                sha256={n[5:]: hashlib.sha256(b).hexdigest() for n, b in files.items()})
    files['hfss/distribution.json'] = (json.dumps(meta, indent=2, sort_keys=True) + '\n').encode('utf-8')
    buffer = io.BytesIO()
    with ZipFile(buffer, 'w') as archive:
        for name, body in sorted(files.items()):
            entry = ZipInfo(name)
            entry.create_system = 3
            entry.external_attr = (0o100755 if name.endswith('.sh') else 0o100644) << 16
            archive.writestr(entry, body, compress_type=ZIP_DEFLATED)
    data = buffer.getvalue()
    with output.open('xb') as stream:
        stream.write(data)
    return dict(edition=meta['edition'], entries=len(files), sha256=hashlib.sha256(data).hexdigest())


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', required=True, type=Path, help='new ZIP; never overwritten')
    parser.add_argument('--controller-source', type=Path, help='authorized, matching Controller checkout (LF)')
    parser.add_argument('--authorized-internal-use', action='store_true',
                        help='confirm permission for local internal packaging; not a redistribution grant')
    args = parser.parse_args()
    try:
        print(json.dumps(build(args.output, args.controller_source, args.authorized_internal_use)))
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
