"""Independent V2 demonstration routes. The existing D2 service is untouched."""

import json
import os
from pathlib import Path
import subprocess
from threading import Lock
from typing import Literal
from uuid import uuid4

from fastapi import HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, ConfigDict, Field

from live_app.settings import LIVE_PYTHON
from studio_ui.shell import page_response
from .archive import archived_study


ROOT = Path(__file__).resolve().parents[1]
WEB = Path(__file__).resolve().parent / 'web'
Arm = Literal['V', 'E', 'P', 'W', 'G', 'G-noHub']


class RunSelection(BaseModel):
    model_config = ConfigDict(extra='forbid')
    case: str = Field(pattern=r'^[a-f0-9]{16}$')
    arm: Arm = 'E'


def science_path():
    configured = os.environ.get('AGR_V2_SCIENCE_ARCHIVE')
    return Path(configured).expanduser().resolve() if configured else (
        ROOT / 'qualification_local/AGR-ARCH-V2-005-FINAL-independent-review.zip')


def live_requirements():
    resources = (
        (LIVE_PYTHON, 'Environnement CPU .venv_live'),
        (science_path(), 'Archive scientifique finale AGR-ARCH-V2-005-FINAL'),
        (ROOT / 'data/AdaptiveGraphRAG_Studio_Resources.zip', 'Archive originale des ressources Studio'),
        (ROOT / 'data/graph_lab_v1/lab.sqlite', 'Base de mentions qualifiée'),
        (ROOT / 'data/graph_lab_spacy_v1/graph.sqlite', 'Base de relations G5 qualifiée'),
        (ROOT / 'qualification_local/AGR-SCI-002.zip', 'Archive SCI-002'),
        (ROOT / 'qualification_local/AGR-SCI-002-B-experiment.zip', 'Signaux SCI-002-B'),
        (ROOT / 'models/live_retrieval/embedding/model.safetensors', 'Poids BGE historiques'),
        (ROOT / 'models/live_retrieval/tokenizer/tokenizer.json', 'Tokenizer de contexte historique'),
    )
    return [label for path, label in resources if not path.is_file()]


def execute_case(selection):
    parent = ROOT / '.runtime' / 'v2-demo'
    parent.mkdir(parents=True, exist_ok=True)
    scratch = parent / uuid4().hex
    scratch.mkdir()
    try:
        cmd = [str(LIVE_PYTHON), '-B', '-X', 'utf8', '-m', 'demo_v2.worker',
               selection.case, selection.arm, str(science_path()), str(scratch)]
        result = subprocess.run(cmd, cwd=ROOT, capture_output=True, timeout=180, check=False,
                                creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        if result.returncode != 0:
            raise ValueError('Le processus V2 a refusé ou n’a pas pu charger les ressources vérifiées.')
        response = json.loads((scratch / 'response.json').read_text(encoding='utf-8'))
        if (response.get('origin'), response.get('case'), response.get('arm')) != (
                'interactive', selection.case, selection.arm):
            raise ValueError('Le résultat ne correspond pas à la sélection.')
        return response
    finally:
        index_dir = scratch / 'local_only'
        for member in ('W_INDEX_medical.json', 'W_INDEX_novel.json'):
            (index_dir / member).unlink(missing_ok=True)
        if index_dir.exists():
            index_dir.rmdir()
        (scratch / 'response.json').unlink(missing_ok=True)
        scratch.rmdir()


def install_demo_v2(app):
    run_lock = Lock()

    def archive_or_error():
        try:
            return archived_study()
        except (OSError, ValueError) as exc:
            raise HTTPException(503, 'Les exports scientifiques V2 sont absents ou leur intégrité a échoué.') from exc

    @app.get('/v2', include_in_schema=False)
    def page():
        return page_response(WEB / 'index.html', 'demo-v2')

    @app.get('/v2/v2.css', include_in_schema=False)
    def css():
        return FileResponse(WEB / 'v2.css', media_type='text/css')

    @app.get('/v2/v2.js', include_in_schema=False)
    def script():
        return FileResponse(WEB / 'v2.js', media_type='application/javascript')

    @app.get('/api/v2/archive')
    def archive():
        return archive_or_error()

    @app.get('/api/v2/status')
    def status():
        missing = live_requirements()
        return {'interactive_available': not missing, 'missing': missing}

    @app.post('/api/v2/run')
    def run(selection: RunSelection):
        if selection.case not in archive_or_error()['parameters']['evaluation']:
            raise HTTPException(404, 'Cas indisponible dans l’espace V2.')
        missing = live_requirements()
        if missing:
            raise HTTPException(503, {'message': 'Exécution locale indisponible.', 'missing': missing})
        if not run_lock.acquire(blocking=False):
            raise HTTPException(409, 'Une exécution V2 est déjà en cours sur ce serveur.')
        try:
            return execute_case(selection)
        except subprocess.TimeoutExpired as exc:
            raise HTTPException(504, 'Le chargement CPU a dépassé trois minutes. Les archives restent consultables.') from exc
        except (OSError, ValueError) as exc:
            raise HTTPException(503, 'Les ressources ou la configuration CPU V2 n’ont pas passé les contrôles. Consultez le guide de lancement.') from exc
        finally:
            run_lock.release()
