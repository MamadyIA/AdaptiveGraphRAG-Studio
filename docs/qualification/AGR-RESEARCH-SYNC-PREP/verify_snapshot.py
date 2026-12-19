"""Verify the exact export and compare it to the live-confirmed public main SHA."""

from collections import Counter
import csv
from hashlib import sha1, sha256
import json
from pathlib import Path
import re
import subprocess
import sys

DOCS = Path(__file__).resolve().parent
ROOT = DOCS.parents[2]
PUBLIC_MAIN = '38e11cecec017521d2b65103cba36b3795e714ce'


def git(*args):
    return subprocess.check_output(['git', *args], cwd=ROOT)


def main():
    snapshot = Path(sys.argv[1]).resolve()
    with (DOCS / 'fichiers-inclus.tsv').open(encoding='utf-8', newline='') as source:
        manifest = {row['chemin']: row for row in csv.DictReader(source, delimiter='\t')}
    actual = {file.relative_to(snapshot).as_posix() for file in snapshot.rglob('*') if file.is_file()}
    if actual != manifest.keys() or (snapshot / '.git').exists():
        raise ValueError('Unexpected export contents or history.')

    main_blobs = {}
    for record in git('ls-tree', '-rz', PUBLIC_MAIN).split(b'\0'):
        if not record:
            continue
        head, name = record.split(b'\t', 1)
        _, kind, oid = head.decode().split()
        if kind == 'blob':
            main_blobs[name.decode()] = oid

    counts = Counter()
    local_drift = []
    byte_total = 0
    with (DOCS / 'ecarts-main.tsv').open('w', encoding='utf-8', newline='') as output:
        writer = csv.writer(output, delimiter='\t')
        writer.writerow(['chemin', 'etat_snapshot_vs_main', 'oid_blob_main', 'oid_blob_snapshot'])
        for name in sorted(actual | main_blobs.keys()):
            public_oid = main_blobs.get(name, '')
            snapshot_oid = ''
            if name not in actual:
                status = 'absent_de_l_instantane'
            else:
                path = snapshot / name
                raw = path.read_bytes()
                byte_total += len(raw)
                record = manifest[name]
                if len(raw) != int(record['octets']) or sha256(raw).hexdigest() != record['sha256']:
                    raise ValueError(f'Export fingerprint mismatch: {name}')
                if record['origine'] == 'Copie exacte' and raw != (ROOT / name).read_bytes():
                    local_drift.append(name)
                if path.suffix == '.py':
                    compile(raw, name, 'exec')
                    counts['python_compile'] += 1
                if path.suffix in {'.js', '.cjs'}:
                    subprocess.run(['node', '--check', str(path)], check=True)
                    counts['javascript_check'] += 1
                snapshot_oid = sha1(f'blob {len(raw)}\0'.encode() + raw).hexdigest()
                status = 'identique' if public_oid == snapshot_oid else ('different' if public_oid else 'ajoute')
            counts[status] += 1
            writer.writerow([name, status, public_oid, snapshot_oid])
    if local_drift:
        raise ValueError(f'Working tree changed since the export: {local_drift}')
    if (snapshot / 'README.md').read_bytes() != (DOCS / 'README-RESEARCH.md').read_bytes():
        raise ValueError('The draft README and exported README differ.')
    links = re.findall(r'\]\(([^)]+)\)', (snapshot / 'README.md').read_text(encoding='utf-8'))
    missing = [ref for ref in links if '://' not in ref and not (snapshot / ref.split('#')[0]).exists()]
    if missing:
        raise ValueError(f'Missing README links: {missing}')
    result = {
        'local_head': git('rev-parse', 'HEAD').decode().strip(), 'public_main_verified': PUBLIC_MAIN,
        'snapshot_files': len(actual), 'snapshot_bytes': byte_total, 'counts': dict(counts),
        'copied_files': sum(row['origine'] == 'Copie exacte' for row in manifest.values()),
        'manifest_sha256': sha256((DOCS / 'fichiers-inclus.tsv').read_bytes()).hexdigest(),
    }
    (DOCS / 'concordance-locale.json').write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(result, indent=2))


if __name__ == '__main__':
    main()
