"""Local D3 page and API. Only valid, nonreserved historical cases are listed."""

import json
from pathlib import Path
import subprocess
from threading import Lock
from typing import Literal
from uuid import uuid4

from fastapi import HTTPException, Request
from fastapi.responses import FileResponse
from pydantic import BaseModel, ConfigDict, Field, model_validator

from live_app import settings
from live_app.generator import generate
from studio_ui.shell import page_response
from studio_ui.d3_flow import diagram

from .evaluate import cohort, paired
from .protocol import GENERATION_LIMIT
from . import archive


WEB = Path(__file__).resolve().parent / 'web'
def demo_markup():
    return (WEB / 'demo.html').read_text(encoding='utf-8').replace('<!-- studio:d3-flow -->', diagram())


class Selection(BaseModel):
    model_config = ConfigDict(extra='forbid')
    case: str | None = Field(default=None, pattern=r'^[a-f0-9]{16}$')
    question: str | None = Field(default=None, min_length=3, max_length=1600)
    domain: Literal['novel', 'medical'] | None = None
    graph: Literal['G1', 'G5'] = 'G1'
    generate: bool = False

    @model_validator(mode='after')
    def source(self):
        if self.case is not None and self.question is None and self.domain is None:
            return self
        if self.case is None and self.domain is not None and self.question is not None:
            self.question = self.question.strip()
            if len(self.question) >= 3 and '<|' not in self.question:
                return self
        raise ValueError('Choisir un cas historique ou saisir une question et un domaine.')


def execute(task):
    directory = settings.ROOT / '.runtime' / 'd3-demo' / uuid4().hex
    directory.mkdir(parents=True)
    task_path, output_path, log_path = (directory / name for name in ('task.json', 'result.json', 'llama.log'))
    try:
        task_path.write_text(json.dumps(task, ensure_ascii=False), encoding='utf-8')
        completed = subprocess.run(
            [str(settings.LIVE_PYTHON), '-B', '-X', 'utf8', '-m', 'demo_d3.worker', str(task_path), str(output_path)],
            cwd=settings.ROOT, capture_output=True, timeout=300, check=False,
            creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0),
        )
        if completed.returncode or not output_path.is_file():
            print(completed.stderr.decode('utf-8', errors='replace')[-4000:], flush=True)
            raise RuntimeError('Le processus D3 a refusé les ressources ou a échoué. Consultez le terminal Studio.')
        result = json.loads(output_path.read_text(encoding='utf-8'))
        if task['generate']:
            result = generate(result, GENERATION_LIMIT, log_path, lambda _: None)
            result['model_calls']['llm'] = 1
        return result
    finally:
        for path in (task_path, output_path, log_path):
            path.unlink(missing_ok=True)
        directory.rmdir()


def install_demo_d3(app, *, runner=execute):
    lock = Lock()

    @app.get('/d3', include_in_schema=False)
    def page():
        template = (WEB / 'index.html').read_text(encoding='utf-8')
        return page_response(template.replace('<!-- studio:d3-demo -->', demo_markup()), 'demo-d3')

    @app.get('/d3/d3.css', include_in_schema=False)
    def css():
        return FileResponse(WEB / 'd3.css', media_type='text/css')

    @app.get('/d3/d3.js', include_in_schema=False)
    def script():
        return FileResponse(WEB / 'd3.js', media_type='application/javascript')

    @app.get('/api/d3/cases')
    def cases(request: Request):
        return [{'case': key, **{k: item[k] for k in ('question', 'domain', 'label')}}
                for key, item in cohort(request.app.state.store).items()]

    @app.get('/api/d3/results')
    def results():
        return archive.verified('retrieval_summary.json')

    @app.get('/api/d3/observations')
    def observations(request: Request):
        rows = archive.observations(cohort(request.app.state.store))
        return [dict(archive.public_metrics(row), model_calls=row['models']) for row in rows.values()]

    @app.get('/api/d3/generation-results')
    def generation_results():
        return archive.generation_metrics()

    @app.get('/api/d3/contrasts')
    def contrasts(request: Request, domain: Literal['novel', 'medical'] | None = None,
                  label: Literal['fact_retrieval', 'complex_reasoning', 'contextual_summarize', 'creative_generation'] | None = None):
        comparisons = archive.verified('retrieval_summary.json')['paired']
        if domain is None and label is None:
            return comparisons
        rows = [row for row in archive.observations(cohort(request.app.state.store)).values()
                if (domain is None or row['domain'] == domain) and (label is None or row['category'] == label)]
        # The published controls compare only GraphRAG routes. The two D2 references cover all routes.
        return [paired(rows, item['reference'], item['experiment'], graph_only=item['reference'] != 'd2')
                for item in comparisons]

    @app.get('/api/d3/archive/{alias}')
    def replay(alias: str, request: Request, graph: Literal['G1', 'G5'] = 'G1'):
        return archive.trace(cohort(request.app.state.store), alias, graph)

    @app.post('/api/d3/run')
    def run(selection: Selection, request: Request):
        origin = request.headers.get('origin')
        if origin and origin != str(request.base_url).rstrip('/'):
            raise HTTPException(403, 'Origine non autorisée.')
        task = selection.model_dump(exclude={'case'})
        if selection.case:
            case = cohort(request.app.state.store).get(selection.case)
            if case is None:
                raise HTTPException(404, 'Cas indisponible dans la cohorte D3.')
            task.update(question=case['question'], domain=case['domain'])
        if not lock.acquire(blocking=False):
            raise HTTPException(409, 'Une exécution D3 est déjà en cours.')
        try:
            return runner(task)
        except subprocess.TimeoutExpired as exc:
            raise HTTPException(504, 'Le processus D3 a dépassé cinq minutes.') from exc
        except (OSError, RuntimeError, ValueError) as exc:
            print(f'D3: {exc}', flush=True)
            raise HTTPException(503, 'L’exécution locale D3 a échoué. Consultez le terminal Studio.') from exc
        finally:
            lock.release()
