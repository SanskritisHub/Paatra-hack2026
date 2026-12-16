import os
import tempfile
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

tmp = tempfile.TemporaryDirectory()
os.environ.update(
    DATABASE_URL="sqlite:///" + str(Path(tmp.name) / "test.db"),
    USE_AI="false",
    MONTHLY_LIMIT="1",
    APP_ENV="development",
    JWT_SECRET="a" * 48,
)


def test_workspaces():
    from app.config import settings
    from app.core.database import Base, engine
    from app.main import app

    Base.metadata.create_all(engine)
    api = TestClient(app, base_url="http://testserver/api/v1/")

    def signup(username):
        account = dict(
            username=username, password="test-password-123", workspace="Sample"
        )
        assert api.post("auth/register", json=account).status_code == 201
        token = api.post("auth/login", json=account).json()["access_token"]
        return {"Authorization": "Bearer " + token}

    a, b = signup("alice"), signup("bob")
    data = {"idea": "demo"}
    assert api.post("jobs", json=data).status_code == 401
    with (
        patch.object(settings, "use_ai", True),
        patch("app.providers.openai.client") as client,
    ):
        client.return_value.responses.create.return_value.output_text = "AI answer"
        job = api.post("jobs", json=data, headers=a).json()["id"]
        assert api.get("jobs/" + job, headers=a).json()["result"] == "AI answer"
        assert api.get("jobs/" + job, headers=b).status_code == 404
        assert api.post("jobs", json=data, headers=a).status_code == 429
        assert api.post("http://testserver/api/pitch", json=data).status_code == 200
        client.return_value.responses.create.assert_called_once()
    assert api.post("jobs", json=data, headers=b).status_code == 202
