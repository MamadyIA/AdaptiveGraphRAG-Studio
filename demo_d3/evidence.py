"""Build the review ZIP from explicit D3 source and evidence files."""

from hashlib import sha256
import json
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

from live_app.settings import ROOT, sha_file


DOCS = ROOT / 'docs/qualification/AGR-D3-FINAL'


def main():
    source = [*sorted((ROOT / 'demo_d3').glob('*.py')), *sorted((ROOT / 'demo_d3/web').glob('*'))]
    integration = [ROOT / relative for relative in (
        'live_app/worker.py', 'live_app/generator.py', 'dashboard_app/server.py', 'studio_ui/shell.py',
        'tests/test_demo_d3.py',
    )]
    reused = [ROOT / relative for relative in (
        'demo_v2/archive.py', 'rag_engine/et25.py', 'rag_engine/et25_archive.py',
        'rag_engine/g5_read_adapter.py', 'rag_engine/information_gap.py', 'rag_engine/network_exploration.py',
    )]
    reused.extend(sorted((ROOT / 'demo_v2/archive').glob('*')))
    results = sorted((DOCS / 'results').glob('*.json'))
    documents = [DOCS / name for name in ('FROZEN_PARAMETERS.json', 'RAPPORT.md', 'DEMONSTRATION.md', 'VERIFICATION.md')]
    files = {*source, *integration, *reused, *results, *documents}
    path = DOCS / 'AGR-D3-FINAL-revue-independante.zip'
    manifest = {}
    temporary = path.with_suffix('.tmp')
    with ZipFile(temporary, 'w', ZIP_DEFLATED) as archive:
        for file in sorted(files):
            key, data = file.relative_to(ROOT).as_posix(), file.read_bytes()
            manifest[key] = {'sha256': sha256(data).hexdigest(), 'bytes': len(data)}
            archive.writestr(key, data)
        archive.writestr('SHA256_MANIFEST.json', json.dumps(manifest, indent=2, sort_keys=True) + '\n')
    with ZipFile(temporary) as archive:
        if archive.testzip() is not None or any(
            sha256(archive.read(name)).hexdigest() != entry['sha256'] for name, entry in manifest.items()
        ):
            raise ValueError('Archive de revue invalide.')
    temporary.replace(path)
    path.with_suffix('.zip.sha256').write_text(f'{sha_file(path)}  {path.name}\n', encoding='utf-8')
    print(f'{len(manifest)} fichiers vérifiés dans {path.name}')


if __name__ == '__main__':
    main()
