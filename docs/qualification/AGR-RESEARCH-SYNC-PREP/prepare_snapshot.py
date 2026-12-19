"""Build a source-only export, without staging content or creating Git objects."""

import argparse
from collections import Counter, defaultdict
import csv
from hashlib import file_digest, sha256
import json
import os
from pathlib import Path
import re
import sqlite3
import subprocess
import sys
from zipfile import ZipFile

DOCS = Path(__file__).resolve().parent
ROOT = DOCS.parents[2]
sys.path.insert(0, str(ROOT))

SOURCE_FOLDERS = {
    'backend', 'dashboard_app', 'demo_d3', 'demo_v2', 'eval_app', 'graph_explorer_app',
    'graph_lab_app', 'human_analysis_app', 'live_app', 'network_analysis_app', 'playground_app',
    'rag_engine', 'scientific_report_app', 'studio_ui', 'tests',
}
SOURCE_TYPES = {'.py', '.js', '.cjs', '.css', '.html', '.json', '.tsv'}
ROOT_FILES = {
    '.gitattributes', '.gitignore', 'CHANGELOG.md', 'Lancer_Studio.cmd', 'README.md',
    'evaluation_admin.py', 'requirements-dev.txt', 'requirements-live.txt', 'requirements-smoke.txt',
    'requirements.txt', 'run_dashboard.py', 'run_evaluation.py', 'run_human_analysis.py',
    'run_live.py', 'run_local.py', 'smoke_original.py', 'studio_launcher.py', 'verify_data.py',
}
SCIENCE_DOCS = {
    'docs/GRAPH_LAB_V1.md', 'docs/source_manifest.json', 'docs/DEMO_V2_GUIDE.md',
    'docs/DEMO_V2_LANCEMENT.md', 'docs/DEMO_V2_RAPPORT_SCIENTIFIQUE.md',
    'docs/qualification/AGR-D3-FINAL/DEMONSTRATION.md', 'docs/qualification/AGR-D3-FINAL/FROZEN_PARAMETERS.json',
    'docs/qualification/AGR-D3-FINAL/RAPPORT.md', 'docs/qualification/AGR-D3-FINAL/VERIFICATION.md',
    'docs/qualification/AGR-STUDIO-OVERVIEW-001/GUIDE.md',
}
D3_RESULTS = {'checks.json', 'generation_results.json', 'generation_summary.json', 'retrieval_summary.json'}
D3_PREFIX = 'docs/qualification/AGR-D3-FINAL/results'
V2_ARCHIVE = 'qualification_local/AGR-ARCH-V2-005-FINAL-independent-review.zip'
V2_SHA = '3f548c4eaa52f82e9b08adc743170d8e2c5938481405ffec8810e314e45aacf9'
V2_MODULES = {
    'feasibility': '7ac88e97cf722b34814f3229b6c744e3f038c273ac8c0c91db1edbd3bea00162',
    'run_experiment': 'b8600dcd12968251cfcd512094b56f1321a04682fc680eb2f7c5875a1c0b133f',
}
SECRET = re.compile(
    rb'(?:gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{35,}|'
    rb'sk-(?:proj-|svcacct-)?[A-Za-z0-9_-]{24,}|hf_[A-Za-z0-9]{24,}|'
    rb'(?:AKIA|ASIA)[A-Z0-9]{16}|AIza[A-Za-z0-9_-]{35}|'
    rb'xox[baprs]-[A-Za-z0-9-]{15,}|-----BEGIN (?:[A-Z]+ )*PRIVATE KEY-----|'
    rb'https?://[^/\s:@]+:[^/\s@]+@)',
)
RESTRICTED_HISTORY = re.compile(
    r'(^|/)(data|models|llama_cpp|qualification_local|human_exports|secrets|\.env(?:\.[^/]+)?)/|'
    r'\.(?:sqlite[^/]*|db3?|gguf|safetensors|parquet|zip|ipynb|pem|key)$|'
    r'(^|/)(private_mapping|retrieval_private)\.json$|human_blind_sample',
)
WORD = re.compile(r'\w+')


def git(*args):
    return subprocess.check_output(['git', *args], cwd=ROOT)


def normalize(value):
    return ' '.join(WORD.findall(value.casefold()))


def write_json(path, value):
    path.write_text(json.dumps(value, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')


def included(name, topology_assets):
    path = Path(name)
    if name in ROOT_FILES or name in SCIENCE_DOCS or name in topology_assets:
        return True
    if name in {f'{D3_PREFIX}/{filename}' for filename in D3_RESULTS}:
        return True
    if name.startswith('docs/history/'):
        return path.suffix == '.md'
    return (len(path.parts) >= 2 and path.parts[0] in SOURCE_FOLDERS
            and path.suffix in SOURCE_TYPES
            and not any(part.startswith('.') or part in ('node_modules', '__pycache__') for part in path.parts))


def verified_source(name):
    path = ROOT / name
    if not path.is_file() or path.is_symlink() or not path.resolve().is_relative_to(ROOT):
        raise ValueError(f'Unsupported source path: {name}')
    return path.read_bytes()


def corpus_lines():
    # The frozen Graph Lab catalogue is read locally and used only for match detection.
    from rag_engine.g5_read_adapter import BASE_HASH
    from contextlib import closing

    source = ROOT / 'data/graph_lab_v1/lab.sqlite'
    with source.open('rb') as handle:
        if file_digest(handle, 'sha256').hexdigest() != BASE_HASH:
            raise ValueError('Graph Lab corpus fingerprint differs from the qualified base.')
    with closing(sqlite3.connect(source.as_uri() + '?mode=ro&immutable=1', uri=True)) as database:
        for text, in database.execute('SELECT text FROM chunks'):
            yield text


def expressions(items):
    terms = sorted(set(items))
    return re.compile('|'.join(re.escape(item) for item in terms)) if terms else None


def private_checks():
    from demo_d3.evaluate import alias
    from rag_engine.resources import ResourceStore

    store = ResourceStore(ROOT / 'data/AdaptiveGraphRAG_Studio_Resources.zip')
    answers = [normalize(row['answer']) for row in store.questions.values() if isinstance(row['answer'], str)]
    reserved = [normalize(store.questions[uid]['question']) for uid in store.reserved_uids]
    private_ids = [*store.reserved_uids, *store._blind, *(alias(uid) for uid in store.reserved_uids)]
    return {
        'reserved_identifiers': expressions([item for item in private_ids if len(item) >= 8]),
        'reserved_question': expressions([item for item in reserved if len(item) >= 24]),
        'reference_answer': expressions([item for item in answers if len(item) >= 32]),
    }


def flag_content(raw, checks):
    flags = ['credential_pattern'] if SECRET.search(raw) else []
    try:
        text = raw.decode('utf-8-sig')
    except UnicodeDecodeError:
        return flags
    plain = normalize(text)
    for name, pattern in checks.items():
        if pattern and pattern.search(text if name == 'reserved_identifiers' else plain):
            flags.append(name)
    return flags


def inspect_history(checks):
    commits = git('rev-list', '--all').decode().splitlines()
    paths_by_sha = defaultdict(set)
    for revision in commits:
        for entry in git('ls-tree', '-rz', revision).split(b'\0'):
            if not entry:
                continue
            meta, name = entry.split(b'\t', 1)
            _, kind, oid = meta.decode().split()
            if kind == 'blob':
                paths_by_sha[oid].add(name.decode())
    findings = defaultdict(set)
    unscanned = set()
    for oid, paths in paths_by_sha.items():
        for name in paths:
            if RESTRICTED_HISTORY.search(name):
                findings['restricted_or_archival_path'].add(name)
        raw = git('cat-file', 'blob', oid)
        try:
            raw.decode('utf-8-sig')
        except UnicodeDecodeError:
            unscanned.update(paths)
        for flag in flag_content(raw, checks):
            findings[flag].update(paths)
    return {'commits': len(commits), 'blobs': len(paths_by_sha), 'binary_paths': len(unscanned),
            'findings': {flag: sorted(paths) for flag, paths in findings.items()}}


def extract_v2():
    path = ROOT / V2_ARCHIVE
    with path.open('rb') as source:
        if file_digest(source, 'sha256').hexdigest() != V2_SHA:
            raise ValueError('V2 archive fingerprint differs from the production pin.')
    with ZipFile(path) as archive:
        for name, expected in V2_MODULES.items():
            member = f'tools/{name}.py'
            raw = archive.read(member)
            if sha256(raw).hexdigest() != expected:
                raise ValueError(f'Unexpected V2 member digest: {member}')
            yield f'research_sources/v2/{name}.py', raw, f'Archive V2 scellée, {member}'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--snapshot', type=Path, required=True)
    parser.add_argument('--history', action='store_true')
    args = parser.parse_args()
    snapshot = args.snapshot.resolve()
    if not snapshot.is_relative_to(ROOT / '.runtime'):
        raise ValueError('Place the unversioned export under .runtime.')
    checks = private_checks()
    if args.history:
        report = inspect_history(checks)
        write_json(DOCS / 'audit-historique.json', report)
        print('Historical commits / blobs:', report['commits'], report['blobs'], flush=True)

    topology_root = 'network_analysis_app/resultats'
    topology_manifest = json.loads(verified_source(f'{topology_root}/manifest.json'))
    topology_assets = {f'{topology_root}/{name}' for name in (*topology_manifest, 'manifest.json')}
    names = set(git('ls-files', '-z', '--cached', '--others', '--exclude-standard').decode().split('\0')) - {''}
    names.update(f'{D3_PREFIX}/{filename}' for filename in D3_RESULTS)
    skipped = [name for name in sorted(names) if not included(name, topology_assets)]
    files = [(name, verified_source(name), 'Copie exacte') for name in sorted(names) if included(name, topology_assets)
             and name not in {'README.md', '.gitattributes', '.gitignore'}]
    files.extend(extract_v2())
    files.extend((
        ('README.md', (DOCS / 'README-RESEARCH.md').read_bytes(), 'README de revue'),
        ('.gitattributes', verified_source('.gitattributes') + b'\n# Reproduce the audited export bytes.\n* -text\n',
         'Attributs du dépôt de revue'),
        ('.gitignore', verified_source('.gitignore') +
         ('\n# Allow only the selected D3 aggregate exports.\n'
          f'!/{D3_PREFIX}/\n/{D3_PREFIX}/*\n' +
          ''.join(f'!/{D3_PREFIX}/{name}\n' for name in sorted(D3_RESULTS))).encode(), 'Exclusions du dépôt de revue'),
    ))
    for asset, digest in topology_manifest.items():
        if sha256(verified_source(f'{topology_root}/{asset}')).hexdigest() != digest:
            raise ValueError(f'Topology asset fingerprint differs: {asset}')

    findings = {}
    for name, raw, _ in files:
        flags = flag_content(raw, checks)
        if os.name == 'nt' and re.search(rb'[A-Za-z]:[/\\]Users[/\\][\w.-]+', raw, re.I):
            flags.append('local_user_path')
        if flags:
            findings[name] = flags

    # Candidate overlaps are reported as file names only, without transmitting corpus text.
    features = defaultdict(set)
    size = 14
    for name, raw, _ in files:
        if Path(name).suffix == '.png':
            continue
        words = WORD.findall(raw.decode('utf-8-sig').casefold())
        for index in range(len(words) - size + 1):
            features[tuple(words[index:index + size])].add(name)
    overlaps = Counter()
    for line in corpus_lines():
        words = WORD.findall(line.casefold())
        for index in range(len(words) - size + 1):
            for name in features.get(tuple(words[index:index + size]), ()):
                overlaps[name] += 1
    write_json(DOCS / 'audit-instantane.json', {'files_scanned': len(files), 'text_findings': findings,
                                               'corpus_overlap_14_words': dict(sorted(overlaps.items())),
                                               'topology_assets_verified': len(topology_manifest)})
    if findings or overlaps:
        raise ValueError('The audit detected candidates to review. See audit-instantane.json.')

    snapshot.mkdir(parents=True)
    with (DOCS / 'fichiers-inclus.tsv').open('w', encoding='utf-8', newline='') as output:
        writer = csv.writer(output, delimiter='\t')
        writer.writerow(['chemin', 'octets', 'sha256', 'origine'])
        for name, raw, origin in sorted(files):
            path = snapshot / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(raw)
            writer.writerow([name, len(raw), sha256(raw).hexdigest(), origin])
    (DOCS / 'fichiers-exclus.txt').write_text('\n'.join(skipped) + '\n', encoding='utf-8')
    print(f'Export prepared: {len(files)} files, {sum(len(raw) for _, raw, _ in files)} bytes.', flush=True)


if __name__ == '__main__':
    main()
