"""Run browser QA with the same lock, preflight and teardown as the Studio launcher."""
import builtins
from pathlib import Path
import subprocess
import sys
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]


def main():
    if len(sys.argv) < 3 or sys.argv[1] not in {"dashboard", "live"}:
        raise SystemExit("Usage: python tests/run_studio_ux_browser.py dashboard|live command [args...]")
    sys.path.insert(0, str(ROOT))
    import studio_launcher as launcher

    def run_browser(_prompt):
        subprocess.run(sys.argv[2:], cwd=ROOT, check=True)
        return ""

    with launcher.single_instance(ROOT / ".studio_launcher.lock"), patch.object(builtins, "input", run_browser):
        launcher.start_mode(sys.argv[1], open_browser=False)


if __name__ == "__main__":
    main()
