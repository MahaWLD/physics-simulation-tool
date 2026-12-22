"""The engine imports only the standard library and pymunk: no drawing, windows, database or app code."""
import json
import subprocess
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent

NOT_ALLOWED = {
    "pygame", "PyQt5", "mysql", "database",  # drawing, windows and storage
    "simulation", "undo_redo", "pygameUI", "passwords", "main",  # the app's own modules
    "Pages", "SimulationTabs", "UI",
}


def test_importing_the_engine_loads_no_drawing_window_database_or_app_modules():
    # a fresh interpreter, so modules other tests have loaded don't count
    code = "import json, sys; import engine; print(json.dumps(sorted(sys.modules)))"
    result = subprocess.run([sys.executable, "-c", code], cwd=PROJECT_ROOT, capture_output=True, text=True,
                            timeout=60)
    assert result.returncode == 0, result.stderr

    loaded = json.loads(result.stdout.strip().splitlines()[-1])
    top_level = {name.split(".")[0] for name in loaded}
    assert "engine" in top_level and "pymunk" in top_level
    assert not top_level & NOT_ALLOWED, sorted(top_level & NOT_ALLOWED)
