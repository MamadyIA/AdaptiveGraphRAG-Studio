"""AdaptiveGraphRAG Studio v1.0.0: local, single-service owner launcher.
No dependencies beyond the existing Studio environments. No downloads.
"""
from __future__ import annotations

import argparse
import asyncio
from dataclasses import dataclass
from contextlib import contextmanager
import os
from pathlib import Path
import re
import secrets
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import threading
import time
import webbrowser

ROOT = Path(__file__).resolve().parent
BUNDLE = ROOT / 'data' / 'AdaptiveGraphRAG_Studio_Resources.zip'
REAL_DB = ROOT / 'data' / 'evaluation.sqlite3'
TEST_DB = ROOT / 'data' / 'evaluation_test.sqlite3'
EXPORT_DIR = ROOT / 'data' / 'human_exports'
PORTS = (8000, 8001, 8002, 8003, 8080)


@dataclass(frozen=True)
class Mode:
    title: str
    port: int
    required: tuple[str, ...]
    database: Path | None = None


MODES = {
    'dashboard': Mode('Espace scientifique (dashboard, graphe, rapport)', 8000,
                      ('dashboard_app/server.py', 'playground_app/routes.py', 'graph_explorer_app/routes.py')),
    'live': Mode('RAG en direct (CPU)', 8003, ('live_app/server.py',)),
    'eval_test': Mode('Evaluation de TEST (notes fictives)', 8001, ('eval_app/server.py',), TEST_DB),
    'eval_real': Mode('Evaluation humaine REELLE', 8001, ('eval_app/server.py',), REAL_DB),
    'admin': Mode('Suivi prive de la collecte reelle', 8002, ('human_analysis_app/server.py',), REAL_DB),
    'closed': Mode('Analyse privee apres cloture', 8002, ('human_analysis_app/server.py',), REAL_DB),
}


@contextmanager
def single_instance(path: Path):
    """OS-level advisory lock, automatically released if the launcher exits."""
    with path.open('a+b') as lock:
        if lock.tell() == 0:
            lock.write(b'0')
            lock.flush()
        lock.seek(0)
        try:
            if os.name == 'nt':
                import msvcrt
                msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            raise RuntimeError('Un autre lanceur Studio est deja actif ou le verrou est inaccessible.') from exc
        try:
            yield
        finally:
            lock.seek(0)
            if os.name == 'nt':
                msvcrt.locking(lock.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                fcntl.flock(lock.fileno(), fcntl.LOCK_UN)


def environment(database: Path | None = None) -> dict[str, str]:
    env = os.environ.copy()
    # Never let an old PowerShell test setting contaminate a real collection.
    env.pop('STUDIO_EVAL_DB', None)
    env['STUDIO_RESOURCES'] = str(BUNDLE)
    env['PYTHONUTF8'] = '1'
    env['PYTHONUNBUFFERED'] = '1'
    if database is not None:
        env['STUDIO_EVAL_DB'] = str(database)
    return env


def busy_ports() -> list[int]:
    busy = []
    for port in PORTS:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            sock.settimeout(0.3)
            if sock.connect_ex(('127.0.0.1', port)) == 0:
                busy.append(port)
    return busy


def assert_ports_free() -> None:
    ports = busy_ports()
    if ports:
        raise RuntimeError('Ports deja occupes : ' + ', '.join(map(str, ports)) +
                           '. Arrete les anciens serveurs avec Ctrl+C dans leurs terminaux. '
                           'Le lanceur ne les arretera pas a ta place.')


def prerequisites(key: str) -> list[str]:
    mode = MODES[key]
    paths = [BUNDLE, *(ROOT / item for item in mode.required)]
    missing = [str(p.relative_to(ROOT)) for p in paths if not p.is_file()]
    if key == 'live' and not missing:
        from live_app import settings as s
        for p in (s.LIVE_PYTHON, s.HF / 'manifest.json', s.GGUF):
            if not p.is_file():
                missing.append(str(p.relative_to(ROOT)))
        try:
            if not s.executable().is_file():
                missing.append('llama_cpp/ : executable absent')
        except RuntimeError as exc:
            missing.append(str(exc))
    return missing


def preflight(key: str) -> None:
    missing = prerequisites(key)
    if missing:
        raise RuntimeError('Prerequis manquants :\n  - ' + '\n  - '.join(missing) +
                           '\nVoir docs/history/README_PHASE7.md pour le mode direct.')
    assert_ports_free()


def export_path(value: str) -> Path:
    """Only use original real export directory, never the test directory."""
    path = Path(value).expanduser()
    if not path.is_absolute():
        path = EXPORT_DIR / path
    path = path.resolve()
    if path.parent != EXPORT_DIR.resolve() or not re.fullmatch(r'human_\d{8}T\d{12}Z\.json', path.name):
        raise ValueError('Choisis un export JSON original dans data/human_exports/.')
    if not path.is_file():
        raise ValueError('Export introuvable.')
    return path


def build_app(key: str, closed_export: Path | None = None):
    """Reuse the phase 1-7 apps with their original loopback and access boundaries."""
    if key == 'dashboard':
        from dashboard_app.server import create_app
        return create_app(bundle_path=BUNDLE)
    if key in ('eval_test', 'eval_real'):
        from eval_app.server import create_app
        return create_app(bundle_path=BUNDLE, db_path=MODES[key].database)
    if key in ('admin', 'closed'):
        from human_analysis_app.server import create_app
        if (key == 'closed') != (closed_export is not None):
            raise ValueError('Un export original et une cloture explicite sont requis.')
        password = secrets.token_urlsafe(24)
        app = create_app(password=password, db_path=REAL_DB, export_path=closed_export,
                         release=(key == 'closed'), bundle_path=BUNDLE)
        print('\nIdentifiant : admin\nMot de passe temporaire : ' + password, flush=True)
        print('Ne pas partager ces identifiants avec les evaluateurs.', flush=True)
        return app
    if key == 'live':
        from live_app.server import create_app
        return create_app()
    raise ValueError('Mode inconnu.')


def run_child(key: str, ready_file: Path, closed_export: Path | None = None) -> None:
    """Child listens for shutdown/EOF on an anonymous pipe, not a public endpoint."""
    import uvicorn
    app = build_app(key, closed_export)
    server = uvicorn.Server(uvicorn.Config(app, host='127.0.0.1', port=MODES[key].port,
                                         reload=False, access_log=False))

    def watch_parent():
        try:
            os.read(sys.stdin.fileno(), 1)  # stop byte or EOF; no buffered stdin lock
        finally:
            server.should_exit = True

    threading.Thread(target=watch_parent, daemon=True).start()

    async def serve():
        async def notify():
            while not server.started and not server.should_exit:
                await asyncio.sleep(0.1)
            if server.started and not server.should_exit:
                ready_file.touch()
        notifier = asyncio.create_task(notify())
        try:
            await server.serve()
        finally:
            notifier.cancel()
            await asyncio.gather(notifier, return_exceptions=True)
    asyncio.run(serve())


def child_options() -> dict:
    if os.name == 'nt':
        # The owner receives Ctrl+C, then requests a graceful shutdown through stdin.
        return {'creationflags': subprocess.CREATE_NEW_PROCESS_GROUP}
    return {'start_new_session': True}


def force_stop(process: subprocess.Popen) -> None:
    if process.poll() is not None:
        return
    # Only the child started by this launcher, never a PID inferred from a port.
    if os.name == 'nt':
        subprocess.run(['taskkill.exe', '/PID', str(process.pid), '/T', '/F'], check=True)
    else:
        os.killpg(process.pid, signal.SIGKILL)
    process.wait(timeout=15)


def graceful_stop(process: subprocess.Popen) -> None:
    if process.stdin and not process.stdin.closed:
        try:
            process.stdin.write(b'stop\n')
            process.stdin.flush()
        except OSError:
            pass
        finally:
            process.stdin.close()
    if process.poll() is not None:
        return
    print('\nArret demande. Une requete en cours doit se terminer.', flush=True)
    while process.poll() is None:
        try:
            process.wait(timeout=10)
        except subprocess.TimeoutExpired:
            print('Arret en cours... Ctrl+C pour les options de secours.', flush=True)
        except KeyboardInterrupt:
            try:
                answer = input('\nForcer l\'arret du service et de ses enfants ? '
                               'Risque de perdre le travail non valide. Tape FORCER : ')
            except (EOFError, KeyboardInterrupt):
                answer = ''
            if answer == 'FORCER':
                force_stop(process)
                return
            print('Arret normal en cours.', flush=True)


def wait_ready(process: subprocess.Popen, marker: Path, timeout: float = 180) -> None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if process.poll() is not None:
            raise RuntimeError(f'Le service a quitte (code {process.returncode}). Consulte les messages precedents.')
        if marker.is_file():
            return
        time.sleep(0.2)
    raise RuntimeError('Le demarrage a depasse le delai de 180 secondes.')


def start_mode(key: str, closed_export: Path | None = None, *, open_browser=True) -> None:
    preflight(key)
    if key == 'closed':
        if closed_export is None:
            raise ValueError('Export requis.')
        closed_export = export_path(str(closed_export))
    elif closed_export is not None:
        raise ValueError('Export reserve au mode cloture.')
    mode = MODES[key]
    url = f'http://127.0.0.1:{mode.port}/' + ('overview' if key == 'dashboard' else '')
    print(f'\nDemarrage : {mode.title}', flush=True)
    if key == 'live':
        print('Le port 8080 doit rester libre : le moteur demarrera lui-meme llama.cpp.', flush=True)
    with tempfile.TemporaryDirectory(prefix='agrag_launcher_') as temp:
        marker = Path(temp) / 'ready'
        args = [sys.executable, '-u', str(Path(__file__).resolve()), '--child', key, '--ready-file', str(marker)]
        if closed_export is not None:
            args.extend(['--closed-export', str(closed_export)])
        process = subprocess.Popen(args, cwd=ROOT, env=environment(mode.database),
                                   stdin=subprocess.PIPE, **child_options())
        try:
            wait_ready(process, marker)
            print(f'\nService pret : {url}', flush=True)
            if open_browser:
                try:
                    if not webbrowser.open(url, new=2):
                        print('Navigateur non ouvert automatiquement. Copie cette adresse.', flush=True)
                except (OSError, webbrowser.Error):
                    print('Ouvre cette adresse manuellement.', flush=True)
            try:
                input('\nENTREE pour fermer ce service et revenir au menu : ')
            except (EOFError, KeyboardInterrupt):
                pass
        finally:
            graceful_stop(process)
    print('Service arrete. Ferme son onglet avant de changer de mode.', flush=True)


def evaluate_cli(database: Path, args: list[str]) -> int:
    # All other Studio services must be stopped; real export has no active writers.
    assert_ports_free()
    if not BUNDLE.is_file() or not (ROOT/'evaluation_admin.py').is_file():
        raise RuntimeError('Ressources ou script evaluation_admin.py manquants.')
    return subprocess.run([sys.executable, '-u', str(ROOT/'evaluation_admin.py'), *args],
                          cwd=ROOT, env=environment(database)).returncode


def collection_confirm() -> bool:
    print('\nCollecte scientifique REELLE : consentement et protocole valides par l\'encadrant,')
    print('evaluateurs independants, sans acces aux autres modules ni aux fichiers prives.')
    return input('Tape COLLECTE pour confirmer : ') == 'COLLECTE'


def manage_evaluators() -> None:
    print('\n1 - Creer un code TEST\n2 - Creer un code REEL\n3 - Etat de la collecte reelle\n'
          '4 - Export prive de la collecte reelle (apres arret)\n0 - Retour')
    choice = input('Choix : ').strip()
    if choice in ('1', '2'):
        test = choice == '1'
        if not test and not collection_confirm():
            return
        prefix = 'TEST-' if test else 'EVAL-'
        label = input(f'Pseudonyme (ex. {prefix}001) : ').strip()
        if not re.fullmatch(re.escape(prefix)+r'[A-Za-z0-9_-]{1,35}', label):
            raise ValueError('Pseudonyme invalide : utilise le prefixe indique, sans nom reel.')
        evaluate_cli(TEST_DB if test else REAL_DB, ['create', label])
    elif choice == '3':
        if REAL_DB.is_file():
            evaluate_cli(REAL_DB, ['status'])
        else:
            print('Aucune base de collecte reelle.')
    elif choice == '4':
        if not REAL_DB.is_file():
            raise RuntimeError('Aucune base de collecte reelle.')
        if input('Export prive, ne pas partager avec les evaluateurs. Tape EXPORTER : ') == 'EXPORTER':
            evaluate_cli(REAL_DB, ['export', '--out', str(EXPORT_DIR)])
            print('Un export ne constitue pas une cloture ; le module prive verifie la completude.')


def choose_closed() -> Path | None:
    files = sorted(EXPORT_DIR.glob('human_*.json'), reverse=True)
    files = [p for p in files if re.fullmatch(r'human_\d{8}T\d{12}Z\.json', p.name)]
    if not files:
        print('Aucun export reel trouve. Utilise la gestion des evaluateurs pour exporter.')
        return None
    for i, path in enumerate(files, 1):
        print(f'{i} - {path.name}')
    choice = input('Numero de l\'export (0 pour annuler) : ').strip()
    if not choice.isdigit() or not 1 <= int(choice) <= len(files):
        return None
    print('Confirme que la collecte est terminee, sans donnees de test, avec au moins deux evaluateurs complets.')
    if input('Tape CLOTURE pour autoriser l\'analyse de cet instantane : ') != 'CLOTURE':
        return None
    return export_path(str(files[int(choice)-1]))


def diagnostic() -> None:
    print('\nPython :', sys.executable)
    print('Dossier :', ROOT)
    print(f'Espace disque libre : {shutil.disk_usage(ROOT).free / 1024**3:.2f} Gio')
    ports = busy_ports()
    print('Ports occupes :', ', '.join(map(str, ports)) if ports else 'aucun')
    print('Base test :', 'presente' if TEST_DB.is_file() else 'absente')
    print('Base reelle :', 'presente' if REAL_DB.is_file() else 'absente')
    for key in ('dashboard','live','eval_test','admin'):
        missing = prerequisites(key)
        print(MODES[key].title + ': ' + ('; '.join(missing) if missing else 'fichiers presents'))
    print('Ce diagnostic verifie la presence des fichiers, pas leur integrite ni l\'inference.')


def menu() -> None:
    print('AdaptiveGraphRAG Studio | v1.0.0 | Lanceur prive (usage local)')
    print('Un seul service a la fois : ferme le service avant de changer de mode.')
    print('Ne laisse pas les participants acceder a ce terminal ou aux fichiers du projet.')
    while True:
        print('\n1 - Espace scientifique (dashboard, graphe, rapport)')
        print('2 - RAG en direct (CPU)\n3 - Evaluation TEST\n4 - Evaluation REELLE')
        print('5 - Suivi administrateur prive\n6 - Gestion des evaluateurs / export')
        print('7 - Analyse apres cloture (export reel)\n8 - Diagnostic\n0 - Quitter')
        try:
            choice = input('Choix : ').strip()
            if choice == '0':
                return
            if choice == '1':
                start_mode('dashboard')
            elif choice == '2':
                start_mode('live')
            elif choice == '3':
                start_mode('eval_test')
            elif choice == '4' and collection_confirm():
                start_mode('eval_real')
            elif choice == '5':
                start_mode('admin')
            elif choice == '6':
                manage_evaluators()
            elif choice == '7':
                assert_ports_free()
                path = choose_closed()
                if path is not None:
                    start_mode('closed', path)
            elif choice == '8':
                diagnostic()
            elif choice != '4':
                print('Choix invalide.')
        except (EOFError, KeyboardInterrupt):
            print('\nFermeture du lanceur.')
            return
        except (RuntimeError, OSError, ValueError, subprocess.SubprocessError) as exc:
            print('\nERREUR :', exc, flush=True)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--diagnostic', action='store_true')
    parser.add_argument('--child', choices=tuple(MODES), help=argparse.SUPPRESS)
    parser.add_argument('--ready-file', type=Path, help=argparse.SUPPRESS)
    parser.add_argument('--closed-export', type=Path, help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.child:
        if args.ready_file is None:
            parser.error('--ready-file requis')
        if (args.child == 'closed') != (args.closed_export is not None):
            parser.error('Export explicite requis uniquement pour le mode cloture.')
        run_child(args.child, args.ready_file,
                  export_path(str(args.closed_export)) if args.closed_export else None)
    elif args.diagnostic:
        diagnostic()
    else:
        try:
            with single_instance(ROOT / '.studio_launcher.lock'):
                menu()
        except (RuntimeError, OSError) as exc:
            print('ERREUR :', exc)
            raise SystemExit(1) from None


if __name__ == '__main__':
    main()
