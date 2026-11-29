"""Paths and frozen IDs. Live mode does not read annotation or replay data."""
from pathlib import Path
import hashlib
import os

ROOT = Path(__file__).resolve().parents[1]
BUNDLE = ROOT / 'data' / 'AdaptiveGraphRAG_Studio_Resources.zip'
MODELS = ROOT / 'models'
GGUF = MODELS / 'qwen2.5-1.5b-instruct-q4_k_m.gguf'
GGUF_SHA = '6a1a2eb6d15622bf3c96857206351ba97e1af16c30d7a74ee38970e434e9407e'
HF = MODELS / 'live_retrieval'
LIVE_PYTHON = ROOT / '.venv_live' / ('Scripts/python.exe' if os.name == 'nt' else 'bin/python')
BUNDLE_SHA = 'fbb022ba2ad8e5287e5f2da879415bb929ea0051c06ae48502d7328b1a40793a'
RETRIEVAL_SHA = '2def97ea59de266d75a38134a2b85dd8136826b5b10151915fc6640c1e025482'
RETRIEVAL_ZIP = 'archives/AdaptiveGraphRAG_Resultats_Complets.zip'
LLAMA_URL = 'http://127.0.0.1:8080'
CONTEXT_SIZE = 4608
MAX_OUTPUT = 512
THREADS = 4

def sha_file(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for block in iter(lambda: f.read(1024*1024), b''):
            h.update(block)
    return h.hexdigest()

def executable():
    name = 'llama-server.exe' if os.name == 'nt' else 'llama-server'
    matches = sorted((ROOT/'llama_cpp').rglob(name))
    if len(matches) != 1:
        raise RuntimeError(f'Un seul {name} est requis dans llama_cpp/ (trouves: {len(matches)}).')
    return matches[0]
