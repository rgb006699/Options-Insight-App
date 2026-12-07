import os
import tempfile

# Configure before the app is imported: offline mock data, throwaway DB, no background jobs.
os.environ["DATA_MODE"] = "mock"
os.environ["ENABLE_SCHEDULER"] = "0"
os.environ["OLLAMA_URL"] = "http://127.0.0.1:9"  # nothing listens here -> keyword fallback
os.environ["GEMINI_API_KEY"] = ""
os.environ["DB_PATH"] = os.path.join(tempfile.mkdtemp(), "test.db")

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402


@pytest.fixture(scope="session")
def client():
    with TestClient(app) as c:
        yield c
