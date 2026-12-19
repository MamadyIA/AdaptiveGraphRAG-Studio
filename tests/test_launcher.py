"""Launcher tests: no live weights, no real participant data."""
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request
import urllib.error
import pytest
import studio_launcher as launch


def test_explicit_db_selection(monkeypatch):
    monkeypatch.setenv('STUDIO_EVAL_DB', 'old-test.sqlite3')
    monkeypatch.setenv('STUDIO_RESOURCES', 'wrong.zip')
    assert launch.environment(launch.REAL_DB)['STUDIO_EVAL_DB'] == str(launch.REAL_DB)
    assert launch.environment(launch.TEST_DB)['STUDIO_EVAL_DB'] == str(launch.TEST_DB)
    assert 'STUDIO_EVAL_DB' not in launch.environment()
    assert launch.environment()['STUDIO_RESOURCES'] == str(launch.BUNDLE)
    assert os.environ['STUDIO_EVAL_DB'] == 'old-test.sqlite3'


def test_occupied_ports_refuse_launch(monkeypatch):
    monkeypatch.setattr(launch, 'busy_ports', lambda: [8001,8080])
    with pytest.raises(RuntimeError, match='8001, 8080'):
        launch.assert_ports_free()


def test_detect_real_occupied_port(monkeypatch):
    with socket.socket() as sock:
        sock.bind(('127.0.0.1', 0))
        sock.listen()
        port = sock.getsockname()[1]
        monkeypatch.setattr(launch, 'PORTS', (port,))
        assert launch.busy_ports() == [port]


def test_missing_resources_and_live_preflight(monkeypatch, tmp_path):
    monkeypatch.setattr(launch, 'ROOT', tmp_path)
    monkeypatch.setattr(launch, 'BUNDLE', tmp_path/'missing.zip')
    assert 'missing.zip' in launch.prerequisites('dashboard')
    with pytest.raises(RuntimeError, match='Prerequis manquants'):
        launch.preflight('live')


def test_export_path_restricted(monkeypatch, tmp_path):
    exports = tmp_path/'human_exports'; exports.mkdir()
    monkeypatch.setattr(launch, 'EXPORT_DIR', exports)
    good = exports/'human_20261129T130001123456Z.json'; good.write_text('{}')
    bad = exports/'human_test.json'; bad.write_text('{}')
    other = tmp_path/good.name; other.write_text('{}')
    assert launch.export_path(good.name) == good.resolve()
    for path in (bad, other, exports/'human_20261129T130001000000Z.json'):
        with pytest.raises(ValueError):
            launch.export_path(str(path))


def test_release_requires_explicit_export():
    with pytest.raises(ValueError):
        launch.build_app('closed')


def test_instance_lock(tmp_path):
    path = tmp_path/'lock'
    with launch.single_instance(path):
        with pytest.raises(RuntimeError):
            with launch.single_instance(path):
                pass
    with launch.single_instance(path):
        pass


def test_graceful_pipe_stop():
    p = subprocess.Popen([sys.executable, '-c', 'import sys; sys.stdin.readline()'], stdin=subprocess.PIPE, **launch.child_options())
    launch.graceful_stop(p)
    assert p.returncode == 0


def test_wait_ready_early_failure(tmp_path):
    p = subprocess.Popen([sys.executable, '-c', 'raise SystemExit(3)'])
    with pytest.raises(RuntimeError, match='code 3'):
        launch.wait_ready(p, tmp_path/'ready', timeout=3)


def test_preflight_refuses_nonexistent_live_models(monkeypatch, tmp_path):
    from live_app import settings

    bundle = tmp_path / 'resources.zip'
    bundle.touch()
    monkeypatch.setattr(launch, 'BUNDLE', bundle)
    monkeypatch.setattr(settings, 'GGUF', launch.ROOT/'models/nonexistent.gguf')
    assert Path('models/nonexistent.gguf') in [Path(x) for x in launch.prerequisites('live')]
