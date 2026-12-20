"""Isolate Flask integration tests from the developer's database and reports."""
import atexit
import gc
import os
from pathlib import Path
import tempfile

# Configure paths before importing the app: startup creates and seeds tables,
# and pipeline.run binds its default output directory at import time.
_workspace = tempfile.TemporaryDirectory(prefix="class-record-tests-")
_root = Path(_workspace.name)
os.environ.update(
    DATABASE_URL="",
    DATABASE_PATH=str(_root / "tests.sqlite3"),
    SEED_RESET="false",
    PYTHON_DOTENV_DISABLED="1",
    BREVO_API_KEY="",
    MAIL_FROM_EMAIL="",
    SESSION_COOKIE_SECURE="false",
)

from pipeline import store
store.DEFAULT_OUTPUT_DIR = str(_root / "processed")

import api
api.LAST_RUN_PATH = str(_root / "processed" / "last_run.json")

from server import app
app.config["TESTING"] = True


@atexit.register
def _cleanup():
    # Release any outstanding SQLite handles before removing files on Windows.
    gc.collect()
    _workspace.cleanup()
