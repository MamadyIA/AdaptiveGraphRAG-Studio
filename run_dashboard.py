"""Run Studio on port 8000, with an archive-free topology preview for new clones."""
import argparse
import os
from pathlib import Path

import uvicorn

if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--public', action='store_true', help='Open the public topology preview')
    args = parser.parse_args()
    default_bundle = Path(__file__).resolve().parent / 'data/AdaptiveGraphRAG_Studio_Resources.zip'
    bundle = Path(os.environ.get('STUDIO_RESOURCES', str(default_bundle)))
    public = args.public or (not bundle.exists() and 'STUDIO_RESOURCES' not in os.environ)
    if public:
        print('Aperçu public · http://127.0.0.1:8000/', flush=True)
    target = 'dashboard_app.public:app' if public else 'dashboard_app.server:app'
    uvicorn.run(target, host='127.0.0.1', port=8000)
