"""Package the overview sources and qualification evidence with per-file digests."""

from hashlib import sha256
import json
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

ROOT = Path(__file__).resolve().parents[3]
DOCS = Path(__file__).resolve().parent
FILES = (
    'README.md', 'dashboard_app/server.py', 'dashboard_app/overview.py', 'dashboard_app/web/overview.html',
    'dashboard_app/web/overview.css', 'dashboard_app/web/overview.js', 'demo_d3/archive.py', 'demo_d3/routes.py',
    'demo_d3/web/index.html', 'demo_d3/web/demo.html', 'demo_d3/web/d3.js', 'demo_d3/web/d3.css',
    'studio_ui/shell.py', 'studio_ui/web/shell.css', 'studio_ui/d3_flow.py', 'studio_ui/web/d3-flow.js',
    'studio_launcher.py', 'tests/test_scientific_overview.py', 'tests/overview_browser.cjs',
    'docs/qualification/AGR-D3-FINAL/results/question_results.json',
    'docs/qualification/AGR-D3-FINAL/results/retrieval_summary.json',
)
DOCUMENTS = ('GUIDE.md', 'QUALIFICATION.md', 'TESTS.md', 'BROWSER_CHECKS.json', 'package_review.py')


def main():
    captures = sorted((DOCS / 'captures').glob('*.png'))
    if len(captures) < 8:
        raise ValueError('Les huit captures du parcours sont requises.')
    sources = [*(ROOT / name for name in FILES), *(DOCS / name for name in DOCUMENTS), *captures]
    archive_path = DOCS / 'AGR-STUDIO-OVERVIEW-001-revue-independante.zip'
    temporary = archive_path.with_suffix('.tmp')
    manifest = {}
    with ZipFile(temporary, 'w', ZIP_DEFLATED) as archive:
        for item in sources:
            relative = item.relative_to(ROOT).as_posix()
            data = item.read_bytes()
            manifest[relative] = {'bytes': len(data), 'sha256': sha256(data).hexdigest()}
            archive.writestr(relative, data)
        archive.writestr('SHA256_MANIFEST.json', json.dumps(manifest, indent=2, sort_keys=True) + '\n')
    with ZipFile(temporary) as archive:
        if archive.testzip() or any(sha256(archive.read(name)).hexdigest() != info['sha256']
                                       for name, info in manifest.items()):
            raise ValueError('Le contrôle du ZIP a échoué.')
    temporary.replace(archive_path)
    archive_path.with_suffix('.zip.sha256').write_text(
        f'{sha256(archive_path.read_bytes()).hexdigest()}  {archive_path.name}\n', encoding='utf-8',
    )
    print(f'{len(manifest)} fichiers vérifiés dans {archive_path.name}')


if __name__ == '__main__':
    main()
