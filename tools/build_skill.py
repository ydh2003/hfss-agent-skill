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
from controller_2021 import COMPONENT, LOCK, component_files

# Deliberately not a directory walk: private profiles, sessions and an installed
# optional runtime must never be pulled into the core archive by accident.
CORE = '''SKILL.md agents/openai.yaml assets/aedt-profile.example.sh assets/ssh_config.example
references/batch.md references/grpc.md references/legacy-2021.md references/controller-2021.md
references/profiles.md references/results.md scripts/aedt.sh scripts/batch.py scripts/export.py
scripts/inventory.py scripts/legacy_task.py scripts/session.py scripts/touchstone.py scripts/variables.py
scripts/controller_2021.py scripts/controller_2021.lock.json'''.split()


def build(output, with_controller=False):
    files = {}
    for name in ['LICENSE', 'LICENSING.md'] + CORE:
        path = ROOT / 'hfss' / name
        if path.resolve(strict=True) != path:
            raise ValueError('linked package input: ' + name)
        files['hfss/' + name] = path.read_bytes().replace(b'\r\n', b'\n')
    if files['hfss/LICENSE'] != (ROOT / 'LICENSE').read_bytes().replace(b'\r\n', b'\n'):
        raise ValueError('Skill MIT license differs from repository license')
    if with_controller:
        for name, body in component_files(COMPONENT).items():
            files['hfss/optional/hfss-controller/' + name] = body
    meta = dict(edition='with-controller' if with_controller else 'core',
                core_license='MIT',
                controller_revision=LOCK['revision'] if with_controller else None,
                controller_license='optional/hfss-controller/LICENSE' if with_controller else None,
                controller_license_id=LOCK['license'] if with_controller else None,
                controller_notice='optional/hfss-controller/NOTICE' if with_controller else None,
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
    parser.add_argument('--with-controller', action='store_true',
                        help='include the pinned PolyForm Noncommercial Controller and Relay')
    args = parser.parse_args()
    try:
        print(json.dumps(build(args.output, args.with_controller)))
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
