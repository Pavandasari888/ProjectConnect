import os
from pathlib import Path
import shutil
import sys
import tempfile

import pytest

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

_TEST_DIR = Path(tempfile.mkdtemp(prefix="project_connect_test_"))
os.environ["DATABASE_URL"] = f"sqlite:///{(_TEST_DIR / 'test.db').as_posix()}"
os.environ["STORAGE_DIR"] = str(_TEST_DIR / "storage")
os.environ["APP_ENV"] = "development"


@pytest.fixture(scope="session", autouse=True)
def cleanup_test_artifacts():
    yield
    shutil.rmtree(_TEST_DIR, ignore_errors=True)
