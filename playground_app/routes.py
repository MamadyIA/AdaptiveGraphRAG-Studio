"""Local-only playground. Reuses the verified, immutable ResourceStore.

No inference, no new annotations and no model deserialization. Reserved question
IDs are checked by ResourceStore.replay before any metadata is read.
"""
from pathlib import Path

from fastapi import HTTPException, Request
from fastapi.responses import FileResponse
from studio_ui.shell import page_response

WEB = Path(__file__).resolve().parent / 'web'


def install_playground(app):
    @app.get('/playground', include_in_schema=False)
    def playground_page():
        return page_response(WEB / 'index.html', 'playground')

    @app.get('/playground.js', include_in_schema=False)
    def playground_script():
        return FileResponse(WEB / 'playground.js', media_type='application/javascript')

    @app.get('/playground.css', include_in_schema=False)
    def playground_css():
        return FileResponse(WEB / 'playground.css', media_type='text/css')

    @app.get('/api/playground/{uid}')
    def playground_replay(uid: str, request: Request):
        store = request.app.state.store
        try:
            replay = store.replay(uid)
        except KeyError:
            raise HTTPException(404, 'Question not available in replay') from None
        question = store.questions[uid]
        # Benchmark evidence is exposed only after the replay allowlist check.
        # It is reference data for evaluation, not a generation input.
        systems = []
        for row in replay['systems']:
            saved = store.generations[uid, row['system']]
            systems.append({**row,
                'valid_citation_count_archived': saved['valid_citations'],
                'invalid_citation_count_archived': saved['invalid_citations'],
            })
        return {
            **replay,
            'systems': systems,
            'benchmark_evidence': question['evidence'],
            'benchmark_source': question['source'],
            'trace_provenance': {
                'category': 'benchmark_reference_not_prediction',
                'classification_probabilities': 'not_archived',
                'risk_signals': 'not_archived',
                'route': 'frozen_retrieval_campaign',
                'budget': 'frozen_retrieval_campaign',
                'answer_and_token_counts': 'frozen_generation_campaign',
                'citation_counts': 'archived_identifier_parser_not_semantic_validation',
                'semantic_scores_per_question': 'not_available_for_replay_questions',
                'live_inference': False,
            },
            'model': {
                'name': store.generation_manifest['config']['model'],
                'revision': store.generation_manifest['config']['revision'],
            },
        }
